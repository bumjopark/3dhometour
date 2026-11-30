// Visual window apertures only. Collision walls and the source home stay intact.
export function wallCells(wall, windows, floorY=0, tolerance=.36) {
  const horizontal=Math.abs(wall.to[0]-wall.from[0])>Math.abs(wall.to[1]-wall.from[1]);
  const axis=horizontal?0:2,normal=horizontal?2:0;
  const length=Math.abs(wall.to[horizontal?0:1]-wall.from[horizontal?0:1]);
  const center=(wall.to[horizontal?0:1]+wall.from[horizontal?0:1])/2;
  const plane=(wall.to[horizontal?1:0]+wall.from[horizontal?1:0])/2;
  const bounds=[-length/2,0,length/2,wall.height],cuts=[];
  for(const f of windows) {
    const normalComponent=horizontal?Math.cos(f.rotationY||0):Math.sin(f.rotationY||0);
    if(Math.abs(normalComponent)<.99 || Math.abs(f.position[normal]-plane)>tolerance)continue;
    const c=f.position[axis]-center,w=f.size[0]-.07,y=f.position[1]-floorY,h=f.size[1]-.07;
    const cut=[Math.max(bounds[0],c-w/2),Math.max(0,y-h/2),Math.min(bounds[2],c+w/2),Math.min(wall.height,y+h/2)];
    if(cut[2]>cut[0] && cut[3]>cut[1])cuts.push(cut);
  }
  if(!cuts.length)return null;
  const xs=[...new Set([bounds[0],bounds[2],...cuts.flatMap(c=>[c[0],c[2]])])].sort((a,b)=>a-b);
  const ys=[...new Set([0,wall.height,...cuts.flatMap(c=>[c[1],c[3]])])].sort((a,b)=>a-b),cells=[];
  for(let i=1;i<xs.length;i++)for(let j=1;j<ys.length;j++) {
    const x=(xs[i-1]+xs[i])/2,y=(ys[j-1]+ys[j])/2;
    if(cuts.some(c=>x>c[0]&&x<c[2]&&y>c[1]&&y<c[3]))continue;
    cells.push({size:horizontal?[xs[i]-xs[i-1],ys[j]-ys[j-1],wall.thickness]:[wall.thickness,ys[j]-ys[j-1],xs[i]-xs[i-1]],position:horizontal?[x,y-wall.height/2,0]:[0,y-wall.height/2,x]});
  }
  return {cells,cuts};
}
