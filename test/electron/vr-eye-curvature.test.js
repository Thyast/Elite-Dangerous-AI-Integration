import assert from 'node:assert/strict';
import test from 'node:test';
import { createEyeCenteredCurvature, eyeCenteredCurvature } from '../../electron/vr-eye-curvature.js';
import { isLookingAtOverlay } from '../../electron/vr-gaze-zoom.js';
import { createVrPlacementAdjustment, getOverlayPlacement } from '../../electron/vr-placement-adjustment.js';
import { getSphericalPlacement, sphereRadius } from '../../electron/vr-sphere.js';

function fakeController({ acceptCurvature = true } = {}) {
  const calls = [];
  return {
    calls,
    setSizeMeters(value) { calls.push(['size', value]); return true; },
    setCurvature(value) { calls.push(['curvature', value]); return acceptCurvature || value === 0; },
    setPlacement(value) { calls.push(['placement', value]); return true; },
    destroy() { calls.push(['destroy']); },
  };
}

const lastCurvature = controller => controller.calls.filter(([kind]) => kind === 'curvature').at(-1)?.[1];

test('an off-axis window is curved around the eyes: rays from the eyes reach exactly its edges', () => {
  const eye = { x: 0, y: 1.4, z: 0 };
  const width = 0.9;
  const distanceOffset = -0.5;
  const radius = sphereRadius(distanceOffset);
  const placement = getSphericalPlacement(-0.6, 0.2, distanceOffset, 0, 0);
  const curvature = eyeCenteredCurvature(width, radius);
  const azimuth = 0.6 / radius;
  const elevation = 0.2 / radius;
  const ray = angle => ({
    position: eye,
    direction: {
      x: -Math.cos(elevation) * Math.sin(angle), y: Math.sin(elevation), z: -Math.cos(elevation) * Math.cos(angle),
    },
  });
  const halfArc = width / radius / 2;
  assert.ok(isLookingAtOverlay(ray(azimuth + halfArc * 0.98), placement, width, curvature));
  assert.ok(isLookingAtOverlay(ray(azimuth - halfArc * 0.98), placement, width, curvature));
  assert.ok(!isLookingAtOverlay(ray(azimuth + halfArc * 1.02), placement, width, curvature));
  assert.ok(!isLookingAtOverlay(ray(azimuth - halfArc * 1.02), placement, width, curvature));
});

test('automatic curvature follows width and radius and ignores manual curvature', () => {
  const raw = fakeController();
  const curved = createEyeCenteredCurvature(raw, { enabled: true, sizeMeters: 0.9, distanceOffset: 0 });
  assert.equal(curved.getCurvatureState().status, 'automatic');
  assert.ok(curved.setSizeMeters(0.45));
  assert.equal(lastCurvature(raw), 0.45 / (2 * Math.PI * 2));
  assert.ok(curved.setEyeRadius(1));
  assert.equal(lastCurvature(raw), 0.45 / (2 * Math.PI));
  assert.ok(curved.setCurvature(0.3));
  assert.equal(lastCurvature(raw), 0.45 / (2 * Math.PI));
  assert.equal(curved.curvatureForWidth(1), 1 / (2 * Math.PI));
  curved.destroy();
  assert.deepEqual(raw.calls.at(-1), ['destroy']);
});

test('a runtime without curved windows keeps the window flat and reports why', () => {
  const raw = fakeController({ acceptCurvature: false });
  const warnings = [];
  const curved = createEyeCenteredCurvature(raw, {
    enabled: true, sizeMeters: 0.9, logger: { warn: message => warnings.push(message) },
  });
  assert.ok(curved.setSizeMeters(0.5));
  assert.equal(lastCurvature(raw), 0);
  assert.equal(curved.getCurvatureState().status, 'unsupported');
  assert.equal(warnings.length, 1);
  assert.equal(curved.curvatureForWidth(0.5), null);
  assert.ok(curved.setSizeMeters(0.6));
  assert.equal(warnings.length, 1);

  const flat = createEyeCenteredCurvature(fakeController(), {
    enabled: false, sizeMeters: 0.9, unsupportedReason: 'OpenXR application integration only displays flat windows.',
  });
  assert.deepEqual(flat.getCurvatureState(), {
    status: 'unsupported', message: 'OpenXR application integration only displays flat windows.',
  });
  assert.equal(flat.curvatureForWidth(0.9), null);
});

test('moving the window closer re-centres its curvature on the eyes', () => {
  const raw = fakeController();
  const controller = createEyeCenteredCurvature(raw, { enabled: true, sizeMeters: 0.9, distanceOffset: 0 });
  const options = {
    vrAnchor: 'world', vrContent: 'interface', vrSizeMeters: 0.9, vrHorizontalOffset: 0, vrVerticalOffset: 0,
    vrDistanceOffset: 0, vrTiltDegrees: 0, vrYawDegrees: 0,
  };
  const placement = getOverlayPlacement('world', 0.9, 0, 0, 0, 0, 0);
  const adjustment = createVrPlacementAdjustment({ controller, options, placement });
  adjustment.handle({ operation: 'begin', session_id: 's' });
  adjustment.handle({ operation: 'move', session_id: 's', axis: 'distance', delta: -0.5 });
  assert.equal(lastCurvature(raw), 0.9 / (2 * Math.PI * 1.5));
});
