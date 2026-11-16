// The globe outline: a hairline around the Earth's edge, so the disc stays readable
// although ocean and background share the `canvas` colour.
import {
  Cartesian3,
  Color,
  ColorGeometryInstanceAttribute,
  CullFace,
  Ellipsoid,
  EllipsoidGeometry,
  GeometryInstance,
  Matrix4,
  PerInstanceColorAppearance,
  PerspectiveFrustum,
  Primitive,
  type Scene,
} from "cesium";

/** Outline thickness on screen, in CSS pixels. */
const OUTLINE_WIDTH_PX = 1;

/**
 * Adds the outline to `scene` and returns a function that removes it.
 *
 * It is a sphere slightly larger than the Earth with only its inside faces drawn. The
 * globe hides all of it except the sliver past the horizon, which shows as a ring.
 */
export function addLimbOutline(scene: Scene, colour: Color): () => void {
  const radiusM = Ellipsoid.WGS84.maximumRadius;
  const shell = new Primitive({
    geometryInstances: new GeometryInstance({
      geometry: new EllipsoidGeometry({
        radii: new Cartesian3(radiusM, radiusM, radiusM),
        vertexFormat: PerInstanceColorAppearance.FLAT_VERTEX_FORMAT,
        stackPartitions: 128,
        slicePartitions: 128,
      }),
      attributes: { color: ColorGeometryInstanceAttribute.fromColor(colour) },
    }),
    appearance: new PerInstanceColorAppearance({
      flat: true,
      translucent: false,
      renderState: {
        depthTest: { enabled: true },
        cull: { enabled: true, face: CullFace.FRONT },
      },
    }),
    asynchronous: false,
  });
  scene.primitives.add(shell);

  // Keep the ring one pixel wide at every zoom by resizing the shell before each frame.
  const resize = () => {
    const frustum = scene.camera.frustum;
    if (!(frustum instanceof PerspectiveFrustum) || !frustum.fovy) return;
    const distanceM = Cartesian3.magnitude(scene.camera.positionWC);
    if (distanceM <= radiusM) return;
    // 1. Angle one pixel covers, in radians.
    const radPerPx = frustum.fovy / scene.canvas.clientHeight;
    // 2. Extra radius that widens the horizon's angle by that much.
    const horizonM = Math.sqrt(distanceM * distanceM - radiusM * radiusM);
    const extraM = OUTLINE_WIDTH_PX * radPerPx * horizonM;
    shell.modelMatrix = Matrix4.fromUniformScale(1 + extraM / radiusM);
  };
  const stopResizing = scene.preRender.addEventListener(resize);

  return () => {
    stopResizing();
    if (!scene.isDestroyed()) scene.primitives.remove(shell);
  };
}
