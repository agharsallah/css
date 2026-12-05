// Several modules change the same materials' shaders (hair.js, skin.js): chain their onBeforeCompile hooks.
export function addShaderPatch(material, key, fn) {
  const prev = material.onBeforeCompile;
  const prevKey = material.customProgramCacheKey;
  material.onBeforeCompile = (shader, renderer) => {
    if (prev) prev(shader, renderer);
    fn(shader, renderer);
  };
  material.customProgramCacheKey = () => `${prevKey ? prevKey.call(material) : ""}|${key}`;
  material.needsUpdate = true;
}
