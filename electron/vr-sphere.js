const DEFAULT_EYE_HEIGHT = 1.4;
const BASE_RADIUS = 2;

export function quaternionFromYawPitch(yawDegrees = 0, pitchDegrees = 0) {
  const halfPitch = (pitchDegrees % 360) * Math.PI / 360;
  const halfYaw = (yawDegrees % 360) * Math.PI / 360;
  return {
    x: Math.cos(halfYaw) * Math.sin(halfPitch),
    y: Math.sin(halfYaw) * Math.cos(halfPitch),
    z: -Math.sin(halfYaw) * Math.sin(halfPitch),
    w: Math.cos(halfYaw) * Math.cos(halfPitch),
  };
}

export function sphereRadius(distanceOffset = 0) {
  return Math.max(0.1, BASE_RADIUS + distanceOffset);
}

/**
 * World-locked placement on a sphere centred on the eyes, with axes fixed to the cockpit.
 * Horizontal/vertical offsets are arc lengths (metres) along the sphere, the distance offset
 * changes its radius, and tilt/yaw are corrections relative to a window facing the eyes.
 */
export function getSphericalPlacement(horizontalOffset = 0, verticalOffset = 0, distanceOffset = 0, tiltDegrees = 0, yawDegrees = 0, origin = null) {
  const radius = sphereRadius(distanceOffset);
  const azimuth = -horizontalOffset / radius;
  const elevation = verticalOffset / radius;
  const local = {
    x: -radius * Math.cos(elevation) * Math.sin(azimuth),
    y: radius * Math.sin(elevation),
    z: -radius * Math.cos(elevation) * Math.cos(azimuth),
  };
  const rotation = quaternionFromYawPitch(
    azimuth * 180 / Math.PI + yawDegrees, elevation * 180 / Math.PI + tiltDegrees,
  );
  if (!origin) {
    return { mode: 'world', position: { x: local.x, y: DEFAULT_EYE_HEIGHT + local.y, z: local.z }, rotation };
  }
  const { position, direction } = origin;
  if (![position?.x, position?.y, position?.z, direction?.x, direction?.y, direction?.z].every(Number.isFinite)
      || Math.hypot(direction.x, direction.z) < 1e-6) {
    throw new Error('A valid forward-facing headset pose is required to recenter COVAS.');
  }
  // Preserve the horizon; only the headset's heading defines the cockpit's forward axis.
  const heading = Math.atan2(-direction.x, -direction.z);
  const sin = Math.sin(heading);
  const cos = Math.cos(heading);
  const qy = Math.sin(heading / 2);
  const qw = Math.cos(heading / 2);
  return {
    mode: 'world',
    position: {
      x: position.x + cos * local.x + sin * local.z,
      y: position.y + local.y,
      z: position.z - sin * local.x + cos * local.z,
    },
    rotation: {
      x: qw * rotation.x + qy * rotation.z,
      y: qw * rotation.y + qy * rotation.w,
      z: qw * rotation.z - qy * rotation.x,
      w: qw * rotation.w - qy * rotation.y,
    },
  };
}
