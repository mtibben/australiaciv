// Australian motifs in the same normalised plinth coordinates as the upstream
// wonder painter. Individual faces, cast shadows and upper-left light keep
// structures readable from the small map sprites through to the City View.
const TAU = Math.PI * 2;
const ink = '#504630';
const sea = '#268a91';

function polygon(g, pts, color, rim) {
  g.beginPath(); g.moveTo(...pts[0]);
  for (let i=1;i<pts.length;i++) g.lineTo(...pts[i]);
  g.closePath(); g.fillStyle=color; g.fill();
  if (rim) { g.strokeStyle=rim; g.lineWidth=.035; g.stroke(); }
}
function line(g, pts, color, width) {
  g.beginPath(); g.moveTo(...pts[0]);
  for(let i=1;i<pts.length;i++) g.lineTo(...pts[i]);
  g.strokeStyle=color; g.lineWidth=width; g.stroke();
}
function oval(g,x,y,rx,ry,color) {
  g.beginPath(); g.ellipse(x,y,rx,ry,0,0,TAU); g.fillStyle=color; g.fill();
}
function ramp(g,x0,y0,x1,y1,...colors) {
  const a=g.createLinearGradient(x0,y0,x1,y1);
  colors.forEach((color,i)=>a.addColorStop(i/(colors.length-1),color));
  return a;
}
function wall(g,x,y,w,d,h,top,front,side) {
  const a=[x-w,y-d],b=[x+w*.70,y-d*1.48],c=[x+w,y],e=[x-w*.72,y+d*.5];
  polygon(g,[a,e,[e[0],e[1]-h],[a[0],a[1]-h]],side,ink);
  polygon(g,[e,c,[c[0],c[1]-h],[e[0],e[1]-h]],front,ink);
  polygon(g,[a,b,c,e].map(([xx,yy])=>[xx,yy-h]),top,ink);
}
function paintOpera(g) {
  oval(g,0,.31,.87,.23,'#2a8392');
  for(let k=0;k<4;k++) line(g,[[-.84+k*.25,.32],[-.68+k*.25,.37],[-.55+k*.25,.35]],'#a5d3cd',.029);
  wall(g,-.01,.23,.87,.22,.14,'#d3b48e','#b18564','#805b4b');
  wall(g,0,.105,.75,.16,.083,'#d9bfa1','#bf9476','#9e765c');
  for(let j=0;j<3;j++) line(g,[[-.62,-.006+j*.035],[.55,-.12+j*.035]],'#d9c5aa',.018);
  // Roof vaults rise off the podium in two offset rows. Their rounded
  // convex backs and straight opening edges separate them from sailboats.
  const shell=(x,y,w,h)=>{
    g.save(); g.translate(x,y); g.scale(w,h);
    g.beginPath(); g.moveTo(0,0); g.quadraticCurveTo(-.24,-.42,-.82,-1);
    g.bezierCurveTo(-.36,-.98,.30,-.90,.70,-.30); g.lineTo(.86,-.07); g.closePath();
    g.fillStyle=ramp(g,-.65,-.9,.52,0,'#fff7dd','#f4f0d8','#b6c3bf','#849b9e'); g.fill();
    g.strokeStyle='#6a756c'; g.lineWidth=.035; g.stroke();
    g.beginPath(); g.moveTo(0,0); g.quadraticCurveTo(.19,-.53,.28,-.75); g.quadraticCurveTo(.64,-.54,.86,-.07);
    g.closePath(); g.fillStyle='#7d9092'; g.fill();
    g.beginPath(); g.moveTo(-.78,-.98); g.quadraticCurveTo(-.34,-.94,.09,-.85);
    g.strokeStyle='#fffcf2'; g.lineWidth=.056; g.stroke();
    g.strokeStyle='rgba(249,246,221,.74)';g.lineWidth=.017;
    for(let i=1;i<5;i++){g.beginPath();g.moveTo(.005,-.015);g.quadraticCurveTo(-.08+i*.035,-.42,-.79+i*.185,-.95+i*.034);g.stroke()}
    g.restore();
  };
  shell(.18,-.24,.53,.93); shell(.49,-.25,.38,.68);
  shell(-.49,.002,.35,.42); shell(-.23,-.014,.51,.73); shell(.10,-.05,.48,.70); shell(.42,-.10,.34,.40);
}
function rock(g,x,y,w,h,colors,shape) {
  g.save(); g.translate(x,y); g.scale(w,h);
  polygon(g,shape,ramp(g,-.7,-1,.55,.08,...colors),'#73452f');
  g.restore();
}
const redRock=['#eaac72','#cd7545','#ad5638','#753d31'];
const buffRock=['#e4ba86','#bf916c','#986e5a','#765444'];
function paintUluru(g) {
  const outline = new Path2D();
  outline.moveTo(-1.13, .20);
  outline.bezierCurveTo(-1.00, .12, -.97, -.18, -.82, -.28);
  outline.bezierCurveTo(-.72, -.31, -.68, -.47, -.53, -.48);
  outline.bezierCurveTo(-.34, -.52, -.17, -.46, .02, -.47);
  outline.bezierCurveTo(.24, -.46, .31, -.36, .49, -.36);
  outline.bezierCurveTo(.70, -.35, .71, -.19, .85, -.14);
  outline.bezierCurveTo(.98, -.10, 1.03, .07, 1.13, .12);
  outline.quadraticCurveTo(.69, .23, .32, .21);
  outline.quadraticCurveTo(-.33, .33, -1.13, .20);
  outline.closePath();

  oval(g, .06, .23, 1.07, .10, 'rgba(90,53,34,.26)');
  g.fillStyle = ramp(g, -.60, -.48, .15, .30, '#e69a56', '#c6673c', '#9a4532');
  g.fill(outline);
  g.save();
  g.clip(outline);
  // Tapered erosion grooves follow the face from the crest to the plain.
  for (const [x, y, width, lean] of [
    [-.76, -.28, .055, -.19], [-.57, -.44, .10, -.17], [-.24, -.40, .06, -.07],
    [.15, -.42, .09, -.07], [.50, -.33, .13, .12], [.77, -.17, .07, .15],
  ]) {
    g.beginPath();
    g.moveTo(x, y);
    g.quadraticCurveTo(x + lean * .2, -.05, x + lean - width, .28);
    g.lineTo(x + lean + width * .4, .27);
    g.quadraticCurveTo(x + lean * .6, .05, x, y);
    g.fillStyle = 'rgba(109,45,35,.45)';
    g.fill();
  }
  g.restore();
  g.lineWidth = .027;
  g.strokeStyle = '#854632';
  g.stroke(outline);
}
function coral(g,x,y,s,color) {
  g.save();g.translate(x,y);g.scale(s,s);g.lineCap='round';
  for(const a of [-.86,-.42,.12,.65]){
    const xx=Math.sin(a)*.58,yy=-Math.cos(a)*.63;
    line(g,[[0,.05],[xx*.35,-.24],[xx,yy]],color,.10);
    line(g,[[xx*.56,-.39],[xx*.56+.15,-.51],[xx*.56+.12,-.65]],color,.06);
    line(g,[[xx*.74,-.43],[xx*.74-.10,-.51]],color,.055);
  }g.restore();
}
function paintReef(g) {
  oval(g,0,.20,.88,.33,'#17666f');oval(g,-.04,.14,.8,.27,'#4eaca4');
  for(const [x,y,s] of [[-.42,-.08,.45],[.36,-.10,.48],[-.16,-.17,.71],[.05,.16,.54],[.53,.13,.40]]){
    oval(g,x,y+.06,s*.53,s*.19,'#3c7972');
    coral(g,x,y,s,s>.59?'#d98c65':x>0?'#c6b484':'#e7a375');
    oval(g,x+s*.21,y+.09,s*.29,s*.12,'#879f67');
  }
  for(const [x,y] of [[-.6,.21],[-.44,.28],[.18,.34],[.61,.23]]) line(g,[[x-.07,y],[x+.04,y+.015]],'#a4ddd1',.03);
}
function gumCanopy(g,x,y,h,shade='#638158',light='#91aa6a') {
  g.save();g.translate(x,y);g.scale(h,h);
  line(g,[[0,.02],[.02,-.48],[-.18,-.68]],'#776850',.074);
  line(g,[[.02,-.4],[.18,-.69]],'#aeaa8d',.043);
  for(const [xx,yy,f] of [[-.18,-.65,.25],[.18,-.67,.23],[0,-.82,.30]]){
    oval(g,xx,yy,f,f*.55,shade);oval(g,xx-.04,yy-.04,f*.83,f*.49,light);
  }g.restore();
}
function paintSisters(g) {
  oval(g,0,.24,.86,.28,'#668265');
  for(const [x,h,y] of [[.44,.71,.11],[.02,1.10,.15],[-.44,.93,.19]]){
    const shape=[[-.27,.14],[-.24,-.19],[-.16,-.47],[-.19,-.68],[-.10,-.86],[.01,-.99],[.12,-.93],[.18,-.75],[.12,-.57],[.18,-.47],[.20,-.2],[.32,.09]];
    rock(g,x,y,.94,h,buffRock,shape);
    line(g,[[x-.16,y-h*.45],[x+.10,y-h*.48]],'#926148',.038);
    line(g,[[x-.13,y-h*.74],[x+.10,y-h*.72]],'#f1c391',.034);
  }
  for(const [x,y] of [[-.66,.36],[.34,.35],[.60,.28]]) gumCanopy(g,x,y,.32);
}
function paintExhibition(g){
  wall(g,0,.24,.80,.22,.35,'#808a75','#ead5af','#b69a74');
  for(let k=0;k<9;k++) {const x=-.47+k*.128;line(g,[[x,.13-k*.013],[x,.015-k*.013]],'#807958',.045);}
  wall(g,0,.01,.36,.21,.39,'#abb09d','#efddb7','#b6a27e');
  oval(g,.02,-.38,.29,.10,'#b29f78');
  g.beginPath();g.moveTo(-.29,-.40);g.bezierCurveTo(-.25,-.66,-.11,-.71,-.05,-.85);
  g.lineTo(.055,-.85);g.bezierCurveTo(.13,-.72,.28,-.58,.31,-.42);g.quadraticCurveTo(.05,-.29,-.29,-.40);
  g.fillStyle=ramp(g,-.25,-.62,.25,-.53,'#b7c6b0','#819a8b','#536e65');g.fill();g.strokeStyle=ink;g.lineWidth=.029;g.stroke();
  for(let i=-1;i<=1;i++)line(g,[[.01,-.82],[i*.10,-.63],[i*.14,-.39]],'#5f7567',.019);
  wall(g,.01,-.80,.07,.044,.12,'#b8be9d','#e6d7b5','#9d997b');
  line(g,[[.01,-.92],[.01,-1.05]],'#b59759',.027);
  for(const x of [-.65,.64]) wall(g,x,.09,.14,.12,.34,'#89917b','#e2caa5','#ae926d');
}
export function paintParliament(g) {
  // The grassed slopes run up to the ridgeline and four stainless-steel
  // legs converge above it, under the flag.
  wall(g,0,.20,.85,.27,.17,'#cabfa6','#e8e4d2','#a9a894');
  polygon(g,[[-.83,-.01],[-.38,-.35],[-.08,-.41],[-.18,-.15],[-.61,.035]],'#8d9c61','#626f4c');
  polygon(g,[[.07,-.19],[.37,-.43],[.79,-.29],[.82,-.11],[.42,-.06]],'#748b5b','#52694a');
  wall(g,.01,.065,.39,.12,.105,'#e8dfc8','#eae7d9','#aba997');
  for(let i=0;i<7;i++) line(g,[[-.24+i*.078,.014-i*.009],[-.24+i*.078,-.065-i*.009]],'#858b80',.025);
  for(const [x,y] of [[-.44,-.26],[.27,-.40],[.46,-.22],[-.17,-.13]]){
    line(g,[[x,y],[.06,-.95]],'#4a5d5c',.060);
    line(g,[[x-.012,y],[.05,-.95]],'#d5e0db',.028);
  }
  line(g,[[.06,-.94],[.06,-1.22]],'#d0d9ce',.027);
  polygon(g,[[.07,-1.22],[.28,-1.19],[.39,-1.21],[.38,-1.04],[.24,-1.025],[.07,-1.06]],'#31496e');
  line(g,[[.09,-1.20],[.17,-1.14]],'#ead9bd',.027);
}
function paintGorge(g){
  oval(g,.01,.23,.85,.27,'#566f52');
  const cliff=[[-.55,.20],[-.51,-.5],[-.40,-.71],[.28,-.69],[.43,-.52],[.5,-.22],[.53,.16],[.14,.1],[-.23,.24]];
  rock(g,-.33,0,.86,.98,redRock,cliff);rock(g,.46,-.05,.64,.75,buffRock,cliff);
  polygon(g,[[-.02,-.12],[.18,-.07],[.05,.12],[.26,.19],[.10,.32],[-.25,.37],[-.04,.19],[-.11,.09]],'#619c96');
  for(const [x,y] of [[-.7,.20],[.35,.24],[.61,.16]])gumCanopy(g,x,y,.30);
}
function paintKakadu(g) {
  paintGorge(g);
  for(const [x,y] of [[-.48,.25],[.38,.28],[.62,.21]])gumCanopy(g,x,y,.47,'#405f43','#768c57');
}
function paintSalt(g){
  oval(g,0,.19,.87,.32,'#b18562');
  polygon(g,[[-.75,.14],[-.60,-.03],[-.38,-.13],[-.25,-.04],[-.09,-.23],[.04,-.19],[.21,-.27],[.38,-.17],[.67,-.18],[.75,-.05],[.47,.04],[.37,.17],[.11,.16],[-.09,.33],[-.38,.29],[-.61,.34]],'#f0dfbd','#d4cdae');
  line(g,[[-.56,.20],[-.23,.13],[-.08,.18],[.13,-.01],[.3,-.01]],'#acc5b9',.044);
}
function paintConvict(g){
  wall(g,0,.20,.72,.25,.40,'#8e775b','#bc926a','#967653');
  for(let i=0;i<8;i++)for(let j=0;j<2;j++)line(g,[[-.40+i*.128,.10-j*.13-i*.013],[-.40+i*.128,.02-j*.13-i*.013]],'#5b5644',.043);
  wall(g,-.61,.095,.12,.12,.64,'#b39973','#c0a17a','#8d7557');
}
function paintRainforest(g){
  const spots=[[-.43,.12,.77],[.05,.02,1.09],[.51,.15,.85],[-.12,.29,.81],[.28,.34,.65]];
  for(const [x,y,h] of spots) gumCanopy(g,x,y,h,'#285945','#629464');
  for(const [x,y] of [[-.53,.28],[.42,.29]])line(g,[[x-.11,y],[x,y-.19],[x+.11,y-.14]],'#9ab06a',.045);
}
function paintPurnululu(g){
  for(const [x,y,w,h] of [[-.44,.04,.40,.86],[.07,-.04,.39,1.03],[.53,.08,.33,.69],[-.07,.27,.43,.78]]){
    g.save();g.translate(x,y);g.scale(w,h);g.beginPath();g.moveTo(-1,.10);
    g.bezierCurveTo(-1,-.17,-.90,-.40,-.69,-.65);g.quadraticCurveTo(-.28,-1.1,.12,-1.02);
    g.bezierCurveTo(.64,-.95,.90,-.32,1,.08);g.quadraticCurveTo(0,.25,-1,.10);
    g.fillStyle=ramp(g,-.85,-.65,.75,-.33,'#e9a363','#ba6b3f','#885333');g.fill();g.clip();
    for(let k=0;k<4;k++){g.beginPath();g.moveTo(-1,-.78+k*.23);g.quadraticCurveTo(.15,-.60+k*.21,1,-.76+k*.21);g.lineWidth=.075;g.strokeStyle='#695b48';g.stroke();}g.restore();
  }
}
function paintBudj(g){
  oval(g,0,.25,.86,.29,'#759072');
  for(let k=0;k<3;k++){const x=-.58+k*.43;line(g,[[x-.10,.27],[x+.06,.06],[x+.02,-.06],[x+.22,-.19]],'#74afaa',.12);
    for(let j=0;j<5;j++) oval(g,x-.06+j*.046,.25-j*.061,.055,.035,'#514f48');}
  gumCanopy(g,.53,.09,.91);gumCanopy(g,-.56,.10,.67);
}
function paintPeak(g) {
  polygon(g,[[-.92,.28],[-.71,-.03],[-.48,-.24],[-.34,-.54],[-.06,-.72],[.14,-.81],[.36,-.67],[.53,-.45],[.72,-.20],[.95,.15],[.48,.29]],'#878b77','#676e60');
  polygon(g,[[-.92,.28],[-.48,-.24],[-.34,-.54],[.14,-.81],[.08,-.64],[-.08,-.49],[-.18,-.24],[-.41,-.1],[-.52,.1]],'#c0b59d');
  line(g,[[-.30,-.47],[-.13,-.67],[.12,-.78],[.19,-.74]],'#e0daca',.06);
}
function paintSharkBay(g) {
  oval(g,0,.20,.88,.34,"#288f99");
  polygon(g,[[-.81,.14],[-.72,-.05],[-.36,-.18],[.10,-.21],[.51,-.15],[.77,-.06],[.58,.015],[.22,-.02],[-.23,.06],[-.45,.13]],"#dfcd98");
  for(const [x,y,k] of [[-.34,.10,.24],[.10,.04,.19],[.51,.09,.13],[-.04,.28,.29]]){
    oval(g,x,y,k,k*.36,"#42766a");oval(g,x-.025,y-.05,k*.79,k*.49,"#797b5e");oval(g,x-.04,y-.083,k*.64,k*.26,"#a6a282");
  }
}
function paintCave(g) {
  const cliff=[[-.83,.18],[-.77,-.28],[-.56,-.63],[-.28,-.82],[.02,-.81],[.31,-.64],[.64,-.53],[.76,-.26],[.81,.14]];
  rock(g,0,.17,1,1,["#dfc498","#bfaa7d","#978562"],cliff);
  g.beginPath();g.moveTo(-.53,.23);g.quadraticCurveTo(-.36,-.41,-.05,-.45);
  g.quadraticCurveTo(.33,-.51,.52,.19);g.closePath();g.fillStyle="#493f35";g.fill();
  for(const [x,y,h] of [[-.34,-.21,.22],[-.20,-.32,.25],[.02,-.38,.43],[.23,-.27,.28]]){
    polygon(g,[[x-.067,y],[x+.075,y-.02],[x+.018,y+h]],"#bb9d72");
  }
  polygon(g,[[-.22,.22],[-.13,-.03],[-.05,.20]],"#c2a77e");
}
function paintFossil(g){
  polygon(g,[[-.83,.17],[-.67,-.29],[-.38,-.55],[.23,-.62],[.72,-.34],[.85,-.03],[.57,.25],[-.17,.33]],"#c6a274","#886d51");
  const trace=(p)=>{line(g,p,"#8e7453",.082);line(g,p,"#e5d4a3",.05);};
  trace([[-.58,.10],[-.30,-.08],[-.02,-.18],[.25,-.27],[.48,-.36]]);
  for(const [x,y] of [[-.29,-.08],[-.13,-.13],[.03,-.19],[.19,-.24]])trace([[x,y],[x+.13,y+.08],[x+.16,y+.19]]);
  oval(g,.49,-.35,.12,.064,"#ddc99c");oval(g,.53,-.37,.028,.02,"#8b7857");
}
function paintDampier(g){
  oval(g,0,.24,.86,.26,"#938056");
  for(const [x,y,w,h] of [[-.46,-.11,.4,.47],[.01,-.31,.48,.48],[.49,-.03,.34,.37],[-.13,.12,.44,.41],[.29,.25,.29,.27]]){
    rock(g,x,y,w,h,["#bd8e66","#92694d","#674f42"],[[-.90,.1],[-.99,-.38],[-.61,-.9],[.12,-1],[.70,-.70],[.95,-.16],[.57,.12],[-.17,.23]]);
    line(g,[[x-w*.72,y-h*.44],[x-w*.50,y-h*.8],[x-w*.04,y-h*.88]],"#ce9d71",.029);
  }
}
export const AU_WONDERS = {
  'shark-bay':['Shallow seagrass coast and stromatolites',paintSharkBay], 'fossil-site':['Fossil-bearing limestone',paintFossil],
  'limestone-cave':['Limestone cave',paintCave], 'dampier-rock':['Weathered rock piles',paintDampier],
  'opera-house':['Sydney Opera House shells',paintOpera], uluru:['Uluṟu sandstone monolith',paintUluru],
  reef:['Coral reef',paintReef], 'three-sisters':['Sandstone towers',paintSisters],
  'royal-exhibition':['Royal Exhibition Building',paintExhibition], parliament:['Parliament House',paintParliament],
  gorge:['Rock gorge',paintGorge], kakadu:['Floodplain and escarpment',paintKakadu],
  'salt-lake':['Salt lake',paintSalt], convict:['Convict-era buildings',paintConvict],
  rainforest:['Rainforest canopy',paintRainforest], purnululu:['Banded sandstone domes',paintPurnululu],
  'budj-bim':['Basalt channels and wetlands',paintBudj], 'australian-peak':['Australian alpine ridge',paintPeak],
};
