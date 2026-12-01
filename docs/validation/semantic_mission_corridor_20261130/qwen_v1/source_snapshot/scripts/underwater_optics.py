"""Bounded RGB-range restoration, not the complete Sea-thru estimator.

Coefficients must be measured in the same numeric domain as the images.
Renderer LDR pairs and linearized camera captures are different calibrations.
"""
import cv2
import numpy as np


def to_domain(rgb, domain):
    x = np.asarray(rgb, np.float32) / 255.
    if domain == 'srgb_linear':
        return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
    if domain != 'renderer_ldr':
        raise ValueError('Unknown radiometric domain')
    return x


def from_domain(x, domain):
    x = np.maximum(x, 0.)
    # One scale for all channels prevents channel clipping from changing hue.
    x = x / np.maximum(1., x.max(axis=-1, keepdims=True))
    if domain == 'srgb_linear':
        x = np.where(x <= .0031308, 12.92*x, 1.055*x**(1/2.4)-.055)
    elif domain != 'renderer_ldr':
        raise ValueError('Unknown radiometric domain')
    return np.uint8(np.clip(np.rint(x*255), 0, 255))


def depth_support(depth, options):
    lo, hi = options['range_m']
    valid = np.isfinite(depth) & (depth > lo) & (depth < hi)
    radius = options['edge_guard_px']
    if radius:
        kernel = np.ones((2*radius+1, 2*radius+1), np.uint8)
        # Invalid neighbours invalidate the restoration support, not navigation.
        full = cv2.erode(valid.astype(np.uint8), kernel,
                         borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
        minimum = cv2.erode(np.where(valid, depth, hi).astype(np.float32), kernel)
        maximum = cv2.dilate(np.where(valid, depth, lo).astype(np.float32), kernel)
        span = maximum-minimum
        valid &= full & (span <= np.maximum(options['edge_guard_m'],
                                            options['edge_guard_relative']*np.where(valid, depth, 0)))
    return valid


def restore(rgb, depth, cfg, return_confidence=False):
    if depth is None or np.shape(depth) != rgb.shape[:2]:
        raise ValueError('Calibrated restoration requires aligned ray range in metres')
    options = cfg['restoration']
    valid = depth_support(depth, options)
    z = np.where(valid, depth, 0.)[..., None]
    direct = np.exp(-z*np.asarray(cfg['attenuation_rgb']))
    scatter = np.asarray(cfg['veiling_rgb'])*(-np.expm1(-z*np.asarray(cfg['backscatter_rgb'])))
    observed = to_domain(rgb, options['domain'])
    signal = observed-scatter
    # A wrong scatter fit must not turn an entire colour channel black.
    plausible = signal.min(axis=2) >= -options['negative_tolerance']
    transmission = direct.min(axis=2)
    fade = np.clip((transmission-cfg['min_transmission'])/options['transmission_fade'], 0, 1)
    confidence = valid*plausible*fade*options['blend']
    if options['support_fade_px']:
        support = valid & plausible
        # Padding gives the image boundary the same taper as invalid depth edges.
        padded = np.pad(support.astype(np.uint8), 1)
        distance = cv2.distanceTransform(padded, cv2.DIST_L2, 3)[1:-1, 1:-1]
        confidence *= np.clip(distance/options['support_fade_px'], 0, 1)
    recovered = np.maximum(signal, 0)*np.minimum(1/np.maximum(direct, 1e-8), cfg['max_gain'])
    recovered *= np.asarray(cfg['neutral_gain_rgb'])
    mixed = observed+(recovered-observed)*confidence[..., None]
    out = from_domain(mixed, options['domain'])
    # Exact pass-through outside supported depth/colour evidence.
    out[confidence == 0] = rgb[confidence == 0]
    metadata = {'restoration_active_fraction': float((confidence > 0).mean()),
                 'restoration_rejected_fraction': float((valid & ~plausible).mean()),
                 'restoration_domain': options['domain'],
                 'restoration_range_m': list(options['range_m'])}
    return (out, metadata, confidence) if return_confidence else (out, metadata)


def luminance_fusion(rgb, cfg):
    """Fuse exposure/detail in a scalar intensity; keep each pixel's RGB ratios.

    Inspired by Ancuti's two-input multiscale fusion, without gray-world or
    automatic red compensation. This is intentionally not a paper reproduction.
    """
    x = np.asarray(rgb, np.float32)/255.
    value = x.max(axis=2)
    exposure = np.minimum(value**cfg['preview_gamma'], value*cfg['preview_max_gain'])
    blur = cv2.GaussianBlur(value, (0, 0), cfg['luma_fusion']['sigma_px'])
    detail = np.maximum(0, value+cfg['luma_fusion']['detail_strength']*(value-blur))
    detail = np.minimum(detail, np.minimum(1., value*cfg['preview_max_gain']))
    inputs = [exposure, detail]
    weights = []
    for a in inputs:
        contrast = np.abs(cv2.Laplacian(a, cv2.CV_32F))
        exposure_weight = np.exp(-((a-.5)**2)/(.2**2*2))
        weights.append(contrast+exposure_weight+.1)
    total = weights[0]+weights[1]
    weights = [w/total for w in weights]
    levels = max(0, min(cfg['luma_fusion']['levels'], int(np.log2(min(value.shape)))-2))
    layers = []
    for a, w in zip(inputs, weights):
        gp, wp = [a], [w]
        for _ in range(levels):
            gp.append(cv2.pyrDown(gp[-1])); wp.append(cv2.pyrDown(wp[-1]))
        lp = [gp[i]-cv2.pyrUp(gp[i+1], dstsize=(gp[i].shape[1], gp[i].shape[0]))
              for i in range(levels)]+[gp[-1]]
        layers.append([v*weight for v, weight in zip(lp, wp)])
    intensity = layers[0][-1]+layers[1][-1]
    for i in reversed(range(levels)):
        layer = layers[0][i]+layers[1][i]
        intensity = cv2.pyrUp(intensity, dstsize=(layer.shape[1], layer.shape[0]))+layer
    # Do not darken or independently clip channels, even near pyramid edges.
    intensity = np.clip(intensity, value, np.minimum(1., value*cfg['preview_max_gain']))
    gain = intensity/np.maximum(value, 1e-8)
    return np.uint8(np.clip(np.rint(x*gain[..., None]*255), 0, 255))


def calibrated_preview(rgb, depth, cfg):
    restored, metadata, confidence = restore(rgb, depth, cfg, return_confidence=True)
    enhanced = luminance_fusion(restored, cfg)
    # Taper exposure too, and retain exact pixels for rejected/weak evidence.
    out = np.uint8(np.clip(np.rint(restored.astype(float)+
                   (enhanced.astype(float)-restored)*confidence[..., None]), 0, 255))
    out[confidence == 0] = rgb[confidence == 0]
    return out, metadata
