import * as THREE from 'three';

// Continuous opacity selection; exported points already require two unmasked
// training views. The fixed mesh is always rendered, including during loading.
export function hybridWeight(alpha, minimum = .5, full = .8) {
  const t = Math.min(1, Math.max(0, (alpha - minimum) / (full - minimum)));
  return t * t * (3 - 2 * t);
}

export function createHybridInterior(renderer) {
  const mesh = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType });
  const splats = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType });
  const material = new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false, toneMapped: false,
    uniforms: { meshImage: { value: mesh.texture }, splatImage: { value: splats.texture } },
    vertexShader: 'varying vec2 uvScreen; void main(){uvScreen=uv; gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader: `
      uniform sampler2D meshImage; uniform sampler2D splatImage;
      varying vec2 uvScreen;
      void main(){
        vec3 fallback=texture2D(meshImage,uvScreen).rgb;
        vec4 photo=texture2D(splatImage,uvScreen);
        float weight=smoothstep(.5,.8,photo.a);
        vec3 color=photo.rgb/max(photo.a,.000001);
        gl_FragColor=vec4(mix(fallback,color,weight),1.);
        #include <colorspace_fragment>
      }`,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material);
  const screen = new THREE.Scene(); screen.add(quad);
  const camera2d = new THREE.Camera(), size = new THREE.Vector2();
  return {
    render(scene, camera, structure, spark, splatMesh) {
      renderer.getDrawingBufferSize(size);
      if (mesh.width !== size.x || mesh.height !== size.y) {
        mesh.setSize(size.x, size.y); splats.setSize(size.x, size.y);
      }
      const target=renderer.getRenderTarget(), background=scene.background;
      const color=renderer.getClearColor(new THREE.Color()), alpha=renderer.getClearAlpha();
      const tone=renderer.toneMapping, exposure=renderer.toneMappingExposure;
      const visibility=[structure.visible,spark.visible,splatMesh.visible];
      try {
        structure.visible=true; spark.visible=false; splatMesh.visible=false;
        renderer.toneMapping=THREE.ACESFilmicToneMapping; renderer.toneMappingExposure=.9;
        renderer.setRenderTarget(mesh); renderer.render(scene,camera);
        structure.visible=false; spark.visible=true; splatMesh.visible=true;
        scene.background=null; renderer.setClearColor(0,0);
        renderer.toneMapping=THREE.NoToneMapping; renderer.toneMappingExposure=1;
        renderer.setRenderTarget(splats); renderer.render(scene,camera);
        renderer.setRenderTarget(target); renderer.render(screen,camera2d);
      } finally {
        scene.background=background; renderer.setClearColor(color,alpha);
        renderer.setRenderTarget(target); renderer.toneMapping=tone; renderer.toneMappingExposure=exposure;
        [structure.visible,spark.visible,splatMesh.visible]=visibility;
      }
    },
    dispose(){mesh.dispose();splats.dispose();quad.geometry.dispose();material.dispose();},
  };
}
