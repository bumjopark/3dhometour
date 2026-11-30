import * as THREE from 'three';
import { lensCrop, lensSourceSize } from './lens.js';

export function createLensEffect(renderer,lens,{clearBeforeWarp=false,sourceMode='target',maxPixels=6000000,maxDimension=8192,maxScale=2,samples=4,sharpen=.45}={}) {
  let frame=null,target=null;
  const state={sourceMode,samples,sharpen:sourceMode==='legacy'?0:sharpen};
  // Copy the finished canvas, after each material's own tone/color decisions.
  // In particular unlit photo planes must not acquire a second ACES transform.
  const material=new THREE.ShaderMaterial({depthTest:false,depthWrite:false,toneMapped:false,
    uniforms:{source:{value:null},sourceTexel:{value:new THREE.Vector2(1,1)},sharpen:{value:state.sharpen},aspect:{value:1},crop:{value:1},tanV:{value:1},d:{value:lens==='panini50'?.5:1},cyl:{value:lens==='cyl'}},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:`varying vec2 vUv;uniform sampler2D source;uniform vec2 sourceTexel;uniform float aspect,crop,tanV,d,sharpen;uniform bool cyl;
      void main(){
        vec2 p=(vUv*2.-1.)*vec2(aspect,1.)*crop;
        float theta=cyl?p.x:atan(p.x/(d+1.))+asin(p.x*d/sqrt((d+1.)*(d+1.)+p.x*p.x));
        float c=cos(theta);float y=cyl?p.y/c:p.y*(d+c)/((d+1.)*c);
        vec2 uv=vec2(tan(theta)/(tanV*aspect),y/tanV)*.5+.5;
        vec4 center=texture2D(source,uv);
        if(sharpen>0.) {
          vec3 a=texture2D(source,uv+vec2(sourceTexel.x,0.)).rgb;
          vec3 b=texture2D(source,uv-vec2(sourceTexel.x,0.)).rgb;
          vec3 e=texture2D(source,uv+vec2(0.,sourceTexel.y)).rgb;
          vec3 f=texture2D(source,uv-vec2(0.,sourceTexel.y)).rgb;
          vec3 lo=min(center.rgb,min(min(a,b),min(e,f))),hi=max(center.rgb,max(max(a,b),max(e,f)));
          center.rgb=clamp(center.rgb+sharpen*(center.rgb-(a+b+e+f)*.25),lo,hi);
        }
        gl_FragColor=center;
      }`});
  const quad=new THREE.Mesh(new THREE.PlaneGeometry(2,2),material),scene=new THREE.Scene(),camera2d=new THREE.Camera(),size=new THREE.Vector2();scene.add(quad);
  return {
    state,
    render(camera,draw) {
      renderer.getDrawingBufferSize(size);
      if(sourceMode==='legacy' && (!frame || frame.image.width!==size.x || frame.image.height!==size.y)) {
        frame?.dispose();frame=new THREE.FramebufferTexture(size.x,size.y);
        frame.minFilter=frame.magFilter=THREE.LinearFilter;
        material.uniforms.source.value=frame;
      }
      material.uniforms.aspect.value=camera.aspect;material.uniforms.crop.value=lensCrop(lens,camera.aspect,camera.fov);material.uniforms.tanV.value=Math.tan(camera.fov*Math.PI/360);
      const previous=renderer.getRenderTarget();
      if(sourceMode==='legacy') {draw();renderer.copyFramebufferToTexture(frame);}
      else {
        const dimensions=lensSourceSize(lens,camera.aspect,camera.fov,size.x,size.y,{maxPixels,maxDimension,maxScale});
        Object.assign(state,dimensions,{outputWidth:size.x,outputHeight:size.y});
        if(!target) {
          target=new THREE.WebGLRenderTarget(dimensions.width,dimensions.height,{depthBuffer:true,samples});
          // Three r180 applies each material's toneMapped and output transfer
          // only to the canvas or a display target. Use its display-target
          // color path, without enabling renderer.xr or creating an XR session.
          // RGBA8 stores finished display values; the warp must not encode again.
          // A browser test covers lit/unlit colors against direct canvas output.
          target.isXRRenderTarget=true;target.texture.colorSpace=renderer.outputColorSpace;
          // Match the multisample renderbuffer and resolve texture explicitly.
          // Display-target encoding is performed by each material's shader.
          target.texture.internalFormat='RGBA8';
          material.uniforms.source.value=target.texture;
        }
        if(target.width!==dimensions.width || target.height!==dimensions.height)target.setSize(dimensions.width,dimensions.height);
        material.uniforms.sourceTexel.value.set(1/dimensions.width,1/dimensions.height);
        try {renderer.setRenderTarget(target);draw();}
        finally {renderer.setRenderTarget(previous);}
      }
      // This full-screen opaque pass overwrites every pixel. Clearing the
      // already finished canvas here creates an unnecessary empty intermediate
      // surface for asynchronous browser compositing. Keep the finished scene
      // until the warp replaces it; retain each material's original color path.
      const autoClear=renderer.autoClear;
      try {renderer.autoClear=clearBeforeWarp && autoClear;renderer.render(scene,camera2d);}
      finally {renderer.autoClear=autoClear;}
    },
    dispose(){frame?.dispose();target?.dispose();quad.geometry.dispose();material.dispose();},
  };
}
