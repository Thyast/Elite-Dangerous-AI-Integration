import { getSphericalPlacement, quaternionFromYawPitch } from './vr-sphere.js';

export function normalizeVrPlacementOptions(opts = {}) {
  return Object.fromEntries([
    'vrHorizontalOffset',
    'vrVerticalOffset',
    'vrDistanceOffset',
    'vrTiltDegrees',
    'vrYawDegrees',
  ].map(key => [key, Number.isFinite(opts[key]) ? opts[key] : 0]));
}

export function getOverlayPlacement(vrAnchor, vrSizeMeters, horizontalOffset = 0, verticalOffset = 0, distanceOffset = 0, tiltDegrees = 0, yawDegrees = 0) {
  if (vrAnchor === 'world') {
    return getSphericalPlacement(horizontalOffset, verticalOffset, distanceOffset, tiltDegrees, yawDegrees);
  }
  const distance = Math.max(0.1, 1.1 + distanceOffset);
  return {
    mode: 'head',
    position: { x: horizontalOffset, y: verticalOffset, z: -distance },
    rotation: quaternionFromYawPitch(yawDegrees, tiltDegrees),
  };
}
