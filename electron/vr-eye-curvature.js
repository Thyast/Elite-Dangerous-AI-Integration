import { sphereRadius } from './vr-sphere.js';

const MAX_CURVATURE = 0.5;

/** Fraction of a full cylinder covered by a window of this width on a cylinder of this radius. */
export function eyeCenteredCurvature(widthMeters, radius) {
  return Math.min(MAX_CURVATURE, widthMeters / (2 * Math.PI * radius));
}

/**
 * Wraps a VR overlay controller so a world-locked window is curved on a cylinder whose axis passes
 * through the eyes: its curvature follows the current width (including adaptive sizing) and radius.
 * Manual curvature requests are ignored while automatic curvature is active. If the runtime rejects
 * curvature (for example the OpenXR application layer, which only composes flat quads), the window
 * stays flat and the reason is reported once.
 */
export function createEyeCenteredCurvature(controller, { enabled, sizeMeters, distanceOffset = 0, logger, unsupportedReason }) {
  let width = sizeMeters;
  let radius = sphereRadius(distanceOffset);
  let state = enabled
    ? { status: 'automatic' }
    : { status: 'unsupported', message: unsupportedReason ?? 'The VR runtime does not support curved windows.' };

  function apply() {
    if (state.status !== 'automatic') return true;
    if (controller.setCurvature(eyeCenteredCurvature(width, radius))) return true;
    state = { status: 'unsupported', message: 'The VR runtime rejected the curved window; it stays flat.' };
    logger?.warn(state.message);
    controller.setCurvature(0);
    return true;
  }

  const overrides = {
    setSizeMeters(value) {
      if (!controller.setSizeMeters(value)) return false;
      width = value;
      return apply();
    },
    setCurvature(value) {
      return state.status === 'automatic' ? apply() : controller.setCurvature(value);
    },
    setEyeRadius(value) {
      radius = value;
      return apply();
    },
    curvatureForWidth(value) {
      return state.status === 'automatic' ? eyeCenteredCurvature(value, radius) : null;
    },
    getCurvatureState: () => ({ ...state }),
  };
  return new Proxy(controller, {
    get(target, property) {
      if (Object.hasOwn(overrides, property)) return overrides[property];
      const value = Reflect.get(target, property, target);
      return typeof value === 'function' ? value.bind(target) : value;
    },
  });
}

export function initialEyeCenteredCurvature(enabled, sizeMeters, distanceOffset, fallback) {
  return enabled ? eyeCenteredCurvature(sizeMeters, sphereRadius(distanceOffset)) : fallback;
}
