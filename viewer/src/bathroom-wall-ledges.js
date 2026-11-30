/** Solid backing for a narrow parallel strip on the bathroom side of a wall. */
export function bathroomWallLedges(home, room, rule) {
  const hits=[];
  for (const wall of home.walls) {
    const axis=wall.from[0]===wall.to[0]?1:wall.from[1]===wall.to[1]?0:null;
    if(axis===null) continue;
    const n=1-axis, fixed=wall.from[n], lo=Math.min(wall.from[axis],wall.to[axis]), hi=Math.max(wall.from[axis],wall.to[axis]);
    const side=Math.sign((room.bounds[n]+room.bounds[n+2])/2-fixed);
    const edge=room.bounds[n+(side>0?0:2)];
    if(!side || Math.abs(fixed+side*wall.thickness/2-edge)>wall.thickness/2 ||
       lo<room.bounds[axis]-wall.thickness/2 || hi>room.bounds[axis+2]+wall.thickness/2) continue;
    for(const back of home.walls) {
      if(back===wall || back.from[n]!==back.to[n] || back.height<wall.height) continue;
      const gap=(fixed-back.from[n])*side-(wall.thickness+back.thickness)/2;
      if(gap < -1e-9 || gap>rule.maximum_face_gap+1e-9) continue;
      const from=Math.max(lo,Math.min(back.from[axis],back.to[axis])),to=Math.min(hi,Math.max(back.from[axis],back.to[axis]));
      const overlap=to-from,coverage=overlap/(hi-lo);
      if(overlap<rule.minimum_overlap || coverage<rule.minimum_backing_fraction) continue;
      // A small protruding end can only disappear inside an existing solid return wall.
      const caps=[];
      let supported=true;
      for(const [a,b] of [[lo,from],[to,hi]]) {
        if(b<=a) continue;
        const cap=home.walls.find(c=>c.from[axis]===c.to[axis] && c.height>=wall.height &&
          c.from[axis]-c.thickness/2<=a && c.from[axis]+c.thickness/2>=b &&
          Math.min(c.from[n],c.to[n])<=Math.min(back.from[n],fixed)-Math.min(wall.thickness,back.thickness)/2 &&
          Math.max(c.from[n],c.to[n])>=Math.max(back.from[n],fixed)+Math.min(wall.thickness,back.thickness)/2);
        if(!cap){supported=false;break;}
        caps.push(cap.id);
      }
      if(supported)hits.push({wall:wall.id,backing:back.id,room:room.id,button:room.name,faceGap:gap,length:hi-lo,overlap,coverage,caps});
    }
  }
  return hits;
}
