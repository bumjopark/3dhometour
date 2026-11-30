/** Actual wall segments, with the appliance's back against the solid face. */
export function applianceAnchors(home,room,size,{gap=.03,endMargin=.08}={}) {
  const [width,,depth]=size, out=[];
  const windows=(home.meshInterior?.fixtures??[]).filter(f=>['window','living-window'].includes(f.type));
  for(const wall of home.walls){
    const [ax,az]=wall.from,[bx,bz]=wall.to,dx=bx-ax,dz=bz-az,length=Math.hypot(dx,dz);
    if(length<width+2*endMargin)continue;
    const tx=dx/length,tz=dz/length,lo=width/2+endMargin,hi=length-lo;
    const projected=((room.bounds[0]+room.bounds[2])/2-ax)*tx+((room.bounds[1]+room.bounds[3])/2-az)*tz;
    for(const along of [...new Set([Math.max(lo,Math.min(hi,projected)),lo,hi])]){
      const wx=ax+tx*along,wz=az+tz*along;
      // A full-height collision backing behind glass is not a solid anchor.
      if(windows.some(f=>{
        const vx=f.position[0]-ax,vz=f.position[2]-az;
        return Math.abs(vx*tz-vz*tx)<.3 && Math.abs(vx*tx+vz*tz-along)<(f.size[0]+width)/2+.08;
      }))continue;
      for(const sign of [-1,1]){
        const nx=-tz*sign,nz=tx*sign,offset=depth/2+(wall.thickness??.16)/2+gap,x=wx+nx*offset,z=wz+nz*offset;
        if(x<room.bounds[0]||x>room.bounds[2]||z<room.bounds[1]||z>room.bounds[3])continue;
        out.push({x,z,rotation:Math.atan2(nx,nz),wall:wall.id,backGap:gap});
      }
    }
  }
  return out;
}
