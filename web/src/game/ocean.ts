// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The sea's shaders, over the waves of waves.ts. One account of the light at every range: the
// slopes a pixel can show come from the cascades near the eye and from the octaves beyond, and the
// variance of those it cannot (out of Cox and Munk's whole) widens the reflection, turns it to the
// facets the eye can see and spreads the sun's glint, so the near sea becomes the far one without a
// line between them. All of it is in the scene's linear light, as the land's materials are lit.
import { LIFTED, RAISED } from './bending'
import { SEA as WASH } from './rotorcraft-wash'
import { CASCADES, ROUGH } from './spectrum'

// Every pattern of the sea is laid from the eye: u_laid holds, for each cascade, where the eye stands on its tile,
// which the engine takes in doubles (sea_lay), so the finest waves are as exact across the world as at the chart's
// origin and nothing jumps when the engine's frame moves.
const real = (value: number, places = 1) => value.toFixed(places) // i18n-format-ok: a number written into GLSL, never shown to a user
const LAID = `uniform vec2 u_laid[${CASCADES.length}]; const float LENGTHS[${CASCADES.length}]=float[${CASCADES.length}](${CASCADES.map((length) => real(length)).join(',')});`
export const FOAM_TILE = 38,
  GUST = [52000, 17000] // m: a tile of the bubble pattern; the gusts' pattern along the wind and across it
// The far sea's waves, from ROLLING.near to ROLLING.far on: a tile of irregular wave slopes (engine.ts build_water_detail)
// laid at three sizes, each turned its own way, its crests bent by a wander kilometres long, and scattered over a lattice of
// cells so that it never repeats (Heitz and Neyret). The cascades' tiles would show their repeats there, and their crests
// lie in even lines from the air.
export const ROLLING = { near: 1200, far: 2400, cells: 256, wander: 6400 } // m; m; cells before their shifts come round again; m, the wander's tile
export const OCTAVES = [
  { length: 610, turn: 0.412, slope: 0.255, speed: 5 },
  { length: 90, turn: 0.028, slope: 0.36, speed: 2 },
  { length: 2650, turn: 0.639, slope: 0.21, speed: 10 },
] // m, a tile's side; radians its crests' axis is turned from the wind; how steep; m/s it runs downwind, as its waves' groups do

export const SHELTER = 0.12 // the share of the waves the reef leaves the lagoon
export const BED = 0.7 // the reflectance a full channel of the lagoon's picture stands for
const SWELL = 11 // s, the swell's period, which the surf's arrival is laid in

export const VERTEX = (wake: string) => `uniform float u_water_half,u_water_on,u_size; uniform vec2 u_mesh,u_curve,u_home_shift; uniform vec4 u_home; uniform sampler2D u_calm; varying vec3 v_world,v_seen; varying float v_height,v_calm; varying vec2 v_plan,v_flat,v_sag;
		${LAID} uniform sampler2D u_displacement0,u_displacement1,u_displacement2;
		${wake}
		vec3 cascade(sampler2D map, int c, float gap){ return textureLod(map,(position.xz+u_laid[c])/LENGTHS[c],log2(max(2.0*u_size*gap/LENGTHS[c],1.0))).xyz; }   // the mip whose texels are twice the local vertex spacing: the waves the mesh cannot carry average away
		void main(){ vec4 wp=modelMatrix*vec4(position,1.0);
		vec2 home=u_home_shift+vec2(u_home.x*wp.x+u_home.z*wp.z, u_home.y*wp.x+u_home.w*wp.z);
		vec2 sag=2.0*wp.xz*u_curve; float fall=wp.x*wp.x*u_curve.x+wp.z*wp.z*u_curve.y;
		float ring=length(position.xz), gap=max(u_mesh.x*ring,u_mesh.y*ring);   // the disc's rings stand apart as their distance
		float calm=0.0; if(u_water_on>0.5) calm=texture2D(u_calm,clamp((home+u_water_half)/(2.0*u_water_half),0.0,1.0)).r;
		vec3 d=(cascade(u_displacement0,0,gap)+cascade(u_displacement1,1,gap)+cascade(u_displacement2,2,gap))*mix(1.0,${SHELTER},calm);
		wp.xz+=d.xz; d.y+=wakes_rise(wp.xz,gap); wp.y+=d.y-fall; v_height=d.y; v_calm=calm; v_flat=position.xz; v_sag=sag; v_world=wp.xyz; v_plan=home; vec4 view=viewMatrix*wp; gl_Position=projectionMatrix*view; ${LIFTED('view')} v_seen=wp.xyz+vec3(0.0,${RAISED('view')},0.0); }`

// What the sea shows with nothing resolved, at a distance or past its mesh: shared with the sky's dome.
export const FACETS = `
	uniform vec2 u_mean_square; uniform vec3 u_reflectance;   // the sea's mean square slope along the wind and across it; the light the open sea's own water gives back
	float mills(float t){ return 1.0/(0.661*t+0.339*sqrt(t*t+5.51)); }   // (1 - Phi(t)) / phi(t)
	// The facets the eye sees of a patch leaning by lean whose hidden slopes have this variance toward the eye: their
	// mean normal, and the patch's area they show it. A facet counts by how far it faces the eye, and not at all past edge on.
	vec3 facets(vec3 V, vec2 lean, float variance, out float shows){
		float h=max(length(V.xz),1.0e-4), s=max(h*sqrt(variance),1.0e-4), a=V.y+dot(lean,V.xz), x=clamp(a/s,-6.0,12.0), q=0.3989423*exp(-0.5*x*x), P;
		if(x<0.0){ float m=mills(-x); P=q*m; shows=s*q*(1.0+x*m); P=m/(s*(1.0+x*m)); }
		else { P=1.0-q*mills(x); shows=a*P+s*q; P/=shows; }
		return normalize(vec3(lean+V.xz*(variance*P),1.0).xzy); }
	float clear_of(float rise, float run, float deviation){ float n=max(rise,1.0e-3)/max(run*deviation,1.0e-4); if(n>4.0) return 1.0; float q=0.3989423*exp(-0.5*n*n); return 1.0/(1.0+max(q/n-q*mills(n),0.0)); }   // Smith: the share of rays rising so that no other wave stands in the way of
	float fresnel(float c){ return 0.02+0.98*pow(clamp(1.0-c,0.0,1.0),5.0); }`

export const FRAGMENT = (chunks: {
  shadow: string
  atmosphere: string
  sky: string
  clock: string
  wake: string
}) => `uniform vec4 u_flares[2]; uniform vec3 u_flare_colour; uniform vec3 u_sun,u_beam; uniform float u_exposure,u_time,u_water_half,u_water_on,u_body,u_glitter,u_size,u_cloud_flat,u_foam_debug; uniform int u_facets; uniform vec2 u_chart,u_foam_laid,u_gust_laid,u_wander_laid; uniform vec4 u_octave_laid[${OCTAVES.length}]; uniform sampler2D u_water,u_surf,u_foam,u_breakers,u_detail,u_rough;   // u_rough: the slopes of the waves longer than a length (spectrum.ts rough)
		varying vec3 v_world,v_seen; varying float v_height,v_calm; varying vec2 v_plan,v_flat,v_sag;
		${chunks.shadow}
		${chunks.atmosphere}
		${chunks.sky}
		${chunks.clock}
		${chunks.wake}
		${WASH}
		${LAID}
		const float OCTAVE[${OCTAVES.length}]=float[${OCTAVES.length}](${OCTAVES.map((octave) => real(octave.length)).join(',')}); const mat2 TURNED[${OCTAVES.length}]=mat2[${OCTAVES.length}](${OCTAVES.map(({ turn }) => `mat2(${real(Math.cos(turn), 6)},${real(Math.sin(turn), 6)},${real(-Math.sin(turn), 6)},${real(Math.cos(turn), 6)})`).join(',')});
		uniform sampler2D u_derivative0,u_derivative1,u_derivative2,u_derivative3;
		vec4 slopes(sampler2D map, int c, vec2 at, vec2 dx, vec2 dy){ return textureGrad(map,(at+u_laid[c])/LENGTHS[c],dx/LENGTHS[c],dy/LENGTHS[c]); }
		vec2 shifted(vec2 cell){ cell=mod(cell,${real(ROLLING.cells)}); return fract(sin(vec2(dot(cell,vec2(127.1,311.7)),dot(cell,vec2(269.5,183.3))))*43758.5453); }
		// One size of the far sea's waves about a place in the wind's axes: its slope, in those axes, blended from the
		// three nearest cells so that it keeps its variance
		vec2 likeliest=vec2(0.0);   // where on its tile the last octave read the cell that weighs most there
		vec2 octave(int n, vec2 at, vec2 dx, vec2 dy){
			vec2 uv=TURNED[n]*at/OCTAVE[n], t=vec2(uv.x-0.57735027*uv.y,1.15470054*uv.y)*3.464+u_octave_laid[n].zw, i=floor(t), f=fract(t); float upper=step(1.0,f.x+f.y);
			vec3 w=mix(vec3(1.0-f.x-f.y,f.x,f.y),vec3(f.x+f.y-1.0,1.0-f.y,1.0-f.x),upper); uv+=u_octave_laid[n].xy; dx=TURNED[n]*dx/OCTAVE[n]; dy=TURNED[n]*dy/OCTAVE[n];
			vec2 a=uv+shifted(i+upper), b=uv+shifted(i+vec2(1.0,0.0)), c=uv+shifted(i+vec2(0.0,1.0)); likeliest=w.x>w.y?(w.x>w.z?a:c):(w.y>w.z?b:c);
			vec2 s=w.x*(textureGrad(u_detail,a,dx,dy).rg-0.5)+w.y*(textureGrad(u_detail,b,dx,dy).rg-0.5)+w.z*(textureGrad(u_detail,c,dx,dy).rg-0.5);
			return s*TURNED[n]*(2.0*inversesqrt(dot(w,w))); }
		float octave_kept(int n, float print){ return clamp(log(OCTAVE[n]/(2.6*max(print,0.1)*2.5))/log(40.0/2.5),0.0,1.0); }   // the share of its slopes a footprint's filter keeps: its waves run from 3 to 40 to a tile, evenly
		vec4 shorter(vec2 at, vec2 dx, vec2 dy, float print){ vec4 d=vec4(0.0); if(print<LENGTHS[2]*0.25) d+=slopes(u_derivative2,2,at,dx,dy); if(print<LENGTHS[3]*0.25) d+=slopes(u_derivative3,3,at,dx,dy); return d; }   // a tile a few footprints across averages to nothing
		vec4 facet(sampler2D map, int c, vec2 at, float print){ return textureLod(map,(at+u_laid[c])/LENGTHS[c],log2(max(u_size*print/LENGTHS[c],1.0))); }   // a facet is far smaller than its pixel, so one even read does for it
		vec2 leaning(vec4 d){ return -vec2(d.x/max(1.0+d.z,0.25),d.y/max(1.0+d.w,0.25)); }   // the displaced surface's slope: the height's gradient over how far the horizontal displacement squeezed it
		vec2 held(float print){ return texture2D(u_rough,vec2((log(6.2831853/(2.6*max(print,4.1/u_size))/${real(ROUGH.low, 4)})/${real(Math.log(ROUGH.high / ROUGH.low), 6)}*${real(ROUGH.count - 1)}+0.5)/${real(ROUGH.count)},0.5)).rg; }   // the slopes a footprint's filter keeps, no finer than the last cascade's own texels
		float leaned(vec2 miss, vec2 variance){ return exp(-0.5*dot(miss*miss,1.0/variance))/(6.2831853*sqrt(variance.x*variance.y)); }
		vec2 winded(vec2 v){ return vec2(dot(v,u_downwind),dot(v,vec2(-u_downwind.y,u_downwind.x))); }
		vec2 unwinded(vec2 v){ return v.x*u_downwind+v.y*vec2(-u_downwind.y,u_downwind.x); }
		vec3 sky_light(vec3 d){ d.y=max(d.y,0.005); vec3 c=at_sky(normalize(d),normalize(u_sun))*u_illuminance; return mix(c,vec3(dot(c,vec3(0.333)))*0.82,u_cloud_flat*0.85); }   // under an overcast the sea mirrors a grey ceiling
		void main(){ vec3 sight=v_world-cameraPosition; float dist=length(sight); vec3 V=-sight/dist, L=normalize(u_sun);
			vec2 wx=dFdx(v_world.xz), wy=dFdy(v_world.xz), ox=dFdx(v_flat), oy=dFdy(v_flat);
			float wake_foam,wake_air,wake_slick; vec2 wake_lean;
			wakes_at(v_world.xz,wx,wy,wake_foam,wake_air,wake_slick,wake_lean);
			float wash_foam,wash_ruffled; vec2 wash_lean; wash_at(v_world.xz,wx,wy,wash_foam,wash_ruffled,wash_lean);
			if(u_foam_debug>3.5){ gl_FragColor=vec4(clamp(wake_foam,0.0,1.0),clamp(wake_slick,0.0,1.0),clamp(length(wake_lean)*8.0,0.0,1.0),clamp(wake_air,0.0,1.0)); return; }
			// Gusts: the wind lies in patches and streaks kilometres long, and roughens the sea under each
			vec2 windward=winded(v_flat), blown=(windward+u_gust_laid)/vec2(${real(GUST[0])},${real(GUST[1])});
			float gust=texture2D(u_foam,blown).b*0.6+texture2D(u_foam,blown*vec2(5.0,3.0)+0.37).a*0.4; gust=clamp((gust-0.5)*3.2,-1.0,1.0);
			// The slopes this pixel can show, and the variance of the rest
			float wide=max(length(ox),length(oy)), narrow=min(length(ox),length(oy)), print=max(wide*0.5,narrow);   // the footprint the textures' filter averages over
			float calm=(1.0-0.3*v_calm)*(1.0-0.8*wake_slick), swells=(1.0-0.88*v_calm)*(1.0-0.8*wake_slick), glassy=(1.0-0.3*v_calm)*(1.0-0.45*wake_slick);   // inside the reef the long waves are shut out, and the wind raises its chop afresh; the wake smooths what the eye resolves, and leaves more of what it does not
			float rolling=smoothstep(${real(ROLLING.near)},${real(ROLLING.far)},dist), whole=1.0/sqrt((1.0-rolling)*(1.0-rolling)+rolling*rolling); vec2 share=vec2(1.0-rolling,rolling)*whole;   // the near sea's part and the far sea's, whose blend keeps their variance
			vec4 longer=vec4(0.0), middling=vec4(0.0), d=vec4(0.0); vec2 kept=vec2(0.0), rolled=vec2(0.0), fine_part=vec2(0.0); vec3 steep=vec3(0.0);
			if(rolling<1.0){ longer=slopes(u_derivative0,0,v_flat,ox,oy)*swells; middling=slopes(u_derivative1,1,v_flat,ox,oy)*swells; d=longer+middling+shorter(v_flat,ox,oy,print)*calm; kept+=held(print)*share.x*share.x; }
			if(rolling>0.0){ vec2 lx=winded(ox), ly=winded(oy), wander=(texture2D(u_detail,windward/${real(ROLLING.wander)}+u_wander_laid).rg-0.5)*2.0;
				steep=vec3(${OCTAVES.map((octave) => real(octave.slope, 3)).join(',')})*vec3(1.0,exp(-dist/6500.0),smoothstep(3000.0,14000.0,dist))*sqrt((u_mean_square.x+u_mean_square.y)/0.069)*swells;
				vec2 longest=steep.z>0.0?octave(2,windward,lx,ly):vec2(0.0), long_part=octave(0,windward+wander*45.0+longest*8.0,lx,ly); fine_part=octave(1,windward+wander*34.0+long_part*5.0,lx,ly)*steep.y;
				rolled=long_part*steep.x+longest*steep.z+fine_part; kept+=vec2(0.0912,0.0418)*dot(steep*steep,vec3(octave_kept(0,print),octave_kept(1,print),octave_kept(2,print)))*share.y*share.y; }
			vec2 drawn=(leaning(d)*share.x+unwinded(rolled)*share.y)*(1.0+0.6*smoothstep(400.0,2400.0,dist)), lean=drawn;   // from the air waves show by more than their own lean, as the ripples gather on their crests: they are drawn steeper with distance
			vec2 hidden=max(u_mean_square-kept,vec2(0.0012))*(1.0+0.45*gust)*glassy*glassy+wash_ruffled;
			vec2 eye=V.xz/max(length(V.xz),1.0e-4), over=winded(eye); over*=over;
			float variance=dot(hidden,over), shown_too=dot(kept,over)*calm*calm;
			// Far off the mesh is flat under slopes that would hide behind one another: a patch turned from the eye there
			// shows what stands before it, so the slopes are biased to the facing ones as the hidden ones are
			float a=V.y+dot(lean,V.xz), reach=max(length(V.xz),1.0e-4), flat_off=smoothstep(60.0,600.0,dist);
			lean+=eye*(0.5*(a+sqrt(a*a+4.0*reach*reach*shown_too*0.5))-a)/reach*flat_off*reach*reach;
			lean+=wake_lean-v_sag; lean+=wash_lean; wake_foam=max(wake_foam,wash_foam);
			float shows; vec3 N=facets(V,lean,variance,shows);
			vec3 R=reflect(-V,N); float up=max(R.y,0.0), aloft=clear_of(up,length(R.xz),sqrt(0.5*(u_mean_square.x+u_mean_square.y))*calm);
			// The light falling on the sea, and what comes back out of the water
			float open=cloud_shadow_open(v_world), level=cloud_shadow_level(open), shade=pow(level,1.0/2.2), hour=mix(1.0,u_shadow_hour,u_cloud_flat);
			vec3 sun=u_beam*max(L.y,0.0)*level, dome=at_sky(normalize(vec3(-L.x,1.2,-L.z)),L)*u_illuminance*3.14159*mix(1.0,level,0.4*(1.0-u_cloud_flat)), falling=sun+dome;
			vec3 reflectance=u_reflectance; float surf=0.0;
			vec2 plan_x=dFdx(v_plan)/(2.0*u_water_half), plan_y=dFdy(v_plan)/(2.0*u_water_half);   // taken outside the branch, for its own edge
			if(u_water_on>0.5&&max(abs(v_plan.x),abs(v_plan.y))<u_water_half){ vec2 plan=(v_plan+u_water_half)/(2.0*u_water_half);
				// The lagoon's bottom: what the satellite saw it give back past the open sea's own, from straight above; aslant the
				// light crosses more water, which takes it as the depth already has. The waves gather the sun into a net on the sand.
				vec3 bed=textureGrad(u_water,plan,plan_x,plan_y).rgb*${real(BED)}; float path=0.5/sqrt(1.0-0.5625*(1.0-V.y*V.y))+0.5/sqrt(1.0-0.5625*(1.0-L.y*L.y));
				if(u_glitter>1.01) bed=mix(vec3(dot(bed,vec3(0.2126,0.7152,0.0722))),bed,0.55);   // by the moon the eye sees little colour
				float shallow=smoothstep(0.03,0.3,bed.r), close=smoothstep(260.0,30.0,dist);
				vec4 rough=texture2D(u_foam,v_plan/83.0), broken=texture2D(u_foam,v_plan.yx/19.0);
				float coral=1.0-smoothstep(0.05,0.14,bed.g); bed*=1.0+mix((rough.b-0.5)*0.16+(broken.a-0.5)*0.08,(rough.r-0.5)*0.8+(broken.r-0.5)*0.35,coral)*smoothstep(2500.0,300.0,dist);   // sand lies in broad faint patches; the coral on the reef in heads
				float gather=max(-(d.z+d.w)*1.6,0.0); bed*=1.0+shallow*close*(min(gather*gather/(gather+0.2),0.6)-0.015)*level;
				reflectance=reflectance*mix(1.0,1.0/(u_glitter*u_glitter),smoothstep(0.0,0.12,bed.g))+bed*pow(clamp(bed/vec3(0.40,0.45,0.42),0.02,1.0),vec3(path*1.0-1.07));
				// Surf: each swell's line breaks as it comes to the reef or the beach, and its foam thins behind it until the next
				vec3 roll=textureGrad(u_surf,plan,plan_x,plan_y).rgb; vec4 along=texture2D(u_foam,v_plan/610.0+0.13), apart=texture2D(u_foam,v_plan/170.0);
				float age=fract(u_time/${real(SWELL)}-atan(roll.g-0.5,roll.r-0.5)/6.2831853+(along.b-0.5)*0.5+(apart.a-0.5)*0.16);
				float line=smoothstep(0.0,0.03,age)*exp(-age*(4.2-2.4*roll.b)), far=1.0-smoothstep(9.0,30.0,wide);
				surf=roll.b*mix(0.33,line*(0.5+0.85*along.a)*mix(1.0,smoothstep(0.22,0.68,rough.r*0.45+broken.r*0.2+apart.b*0.35),smoothstep(0.02,0.22,age)),far*smoothstep(0.04,0.3,length(roll.rg-0.5))); }
			vec2 lay=(windward+u_foam_laid)/${real(FOAM_TILE)}, lx=winded(ox)/${real(FOAM_TILE)}, ly=winded(oy)/${real(FOAM_TILE)}; vec4 tile=textureGrad(u_foam,lay,lx,ly), fleck=textureGrad(u_foam,lay*5.0+0.31,lx*5.0,ly*5.0);
			vec2 torn=(vec2(tile.b+fleck.b*0.5,tile.a+fleck.a*0.5)-0.75)*3.5;   // m: foam's edge is torn, not the grid's own
			vec2 foamed=rolling<1.0?slopes(u_breakers,0,v_flat+torn,ox,oy).rg*(1.0-rolling)*(1.0-v_calm)*(1.0-wake_slick)*(1.0+0.6*gust):vec2(0.0);   // a cap lies on the wave that broke, so it goes with the cascades
			float crest=clamp(v_height*0.22,0.0,1.0)*smoothstep(1600.0,200.0,dist);
			float through=pow(max(dot(-V.xz,L.xz)/max(length(V.xz)*length(L.xz),1.0e-4),0.0),2.0);   // a low sun beyond a crest shines through it to the eye
			reflectance+=vec3(0.004,0.05,0.052)*crest*(0.35+0.9*through)*(1.0-0.85*L.y)+vec3(0.022,0.085,0.098)*clamp(foamed.g,0.0,1.0)*0.4+vec3(0.042,0.105,0.112)*wake_air*0.8;
			vec3 water=reflectance*falling*0.3183;
			// The sky the facets mirror; a ray sent down meets the next wave, whose own reflection of the sky it takes
			float F=fresnel(max(dot(N,V),0.0));
			vec3 above=sky_light(vec3(R.x,abs(R.y)+0.02,R.z)), sky=mix(mix(water,above,0.35),above,aloft)*mix(pow(mix(shade,1.0,0.25),2.2),0.8,u_cloud_flat);   // an overcast's ceiling is itself the light, and mirrored whole
			vec3 col=mix(water,sky,F);
			// The sun's glint: the share of the hidden slopes that mirror it to the eye
			vec3 H=normalize(L+V); vec2 aim=H.xz/max(H.y,0.05);   // the slope that mirrors it
			float density=leaned(winded(aim-lean),hidden+0.0006), tilt=1.0+dot(aim,aim);
			// In the glint a few of the pixel's facets stand for it, each at a finer footprint: its light gathers on the
			// facets that mirror the sun, as glitter does, and still averages the pixel's own share of it
			if(u_facets>0&&density>0.02){ float facet_print=print*mix(0.06,0.35,smoothstep(0.1,1.6,print)); vec2 finer=max(u_mean_square-held(facet_print)*share.x*share.x-vec2(0.0912,0.0418)*dot(steep*steep,vec3(octave_kept(0,print),octave_kept(1,facet_print),octave_kept(2,print)))*share.y*share.y,vec2(0.0012))*(1.0+0.45*gust)*glassy*glassy*(1.0-0.7*smoothstep(400.0,3000.0,dist))+0.0006+wash_ruffled, own=aim-(lean-drawn); float steeper=1.0+0.25*smoothstep(400.0,2400.0,dist); density=0.0;
				for(int i=0;i<u_facets;i++){ vec2 o=vec2(i<2?-0.125:0.125,i%2==0?-0.375:0.375), leant=vec2(0.0); if(i%3!=0) o=o.yx; vec2 at=v_flat+ox*o.x+oy*o.y;
					if(rolling<1.0){ vec4 e=longer+(print>0.5?facet(u_derivative1,1,at,facet_print)*swells:middling); if(facet_print<LENGTHS[2]*0.25) e+=facet(u_derivative2,2,at,facet_print)*calm; if(facet_print<LENGTHS[3]*0.25) e+=facet(u_derivative3,3,at,facet_print)*calm; leant+=leaning(e)*share.x; }
					if(rolling>0.0) leant+=unwinded(rolled-fine_part+(textureLod(u_detail,likeliest+TURNED[1]*winded(at-v_flat)/OCTAVE[1],log2(max(512.0*facet_print/OCTAVE[1],1.0))).rg-0.5)*2.0*TURNED[1]*steep.y)*share.y;   // the shortest of the far sea's waves alone, read finer
					density+=leaned(winded(own-leant*steeper),finer)/float(u_facets); } }
			col+=u_beam*u_glitter*level*(1.0-u_cloud_flat)*fresnel(max(dot(H,V),0.0))*density*tilt*tilt/(4.0*max(shows,0.03))*clear_of(L.y,length(L.xz),sqrt(0.5*(u_mean_square.x+u_mean_square.y)));
			// Parachute flares over the sea: what the water gives back of each one's light, evened out close about a fire on the sea, which is no point, and its glint on the slopes that mirror it
			float flares=0.0;
			for(int i=0;i<2;i++) if(u_flares[i].w>0.0){ vec3 to=u_flares[i].xyz-v_world; float far=dot(to,to), lit=u_flares[i].w/max(far,1.0); vec3 l=to/sqrt(max(far,1.0)), h=normalize(l+V); vec2 leant=h.xz/max(h.y,0.05); float slant=1.0+dot(leant,leant);
				float even=lit/(1.0+lit*(1.0-smoothstep(20.0,80.0,to.y))); flares+=even*max(l.y,0.0); col+=u_flare_colour*(even*reflectance*max(l.y,0.0)*0.3183+lit*u_glitter*fresnel(max(dot(h,V),0.0))*leaned(winded(leant-lean),hidden+0.0006)*slant*slant/(4.0*max(shows,0.03))); }
			// Foam: a cover the waves laid (waves.ts), its edge as soft as that lies and the water showing through its
			// bubble pattern, white by the light on it. A cap is lost to the eye from the air, so none pepper the sea there.
			float squeeze=(1.0+d.z)*(1.0+d.w), spill=smoothstep(0.30,0.02,squeeze)*(1.0-v_calm)*0.4;   // the short crests' own, at the eye's own detail
			float caps=max(foamed.r,spill)*(1.0-0.92*smoothstep(400.0,2000.0,dist)), cover=clamp(max(max(caps,surf*1.25),wake_foam),0.0,1.0), grain=tile.r*0.4+tile.g*0.22+fleck.r*0.23+fleck.g*0.15;
			float lace=smoothstep(0.05,0.9,cover)*mix(0.22,0.92,smoothstep(0.32,0.78,grain+0.12*cover)), fine=1.0-smoothstep(0.5,2.5,narrow);
			float mask=mix(cover*0.62,lace,fine);
			if(u_foam_debug>0.5){ gl_FragColor=v_calm>0.01?vec4(0.0,0.0,1.0,1.0):vec4(vec3(mask),1.0); return; }
			vec3 white=vec3(0.74,0.86,0.97)*(0.66+0.28*tile.g+0.26*fleck.r)*(sun*(0.55+0.45*max(dot(N,L),0.0)/max(L.y,0.05))+dome+u_flare_colour*flares)*0.3183;
			col=mix(col,white,clamp(mask,0.0,0.96));
			col*=hour;
			float off; vec3 way=at_straight(normalize(v_seen-cameraPosition),off);   // as the sky's dome draws the sea past the mesh
			if(dist>70000.0) col=mix(col,sea_far(way,L)*hour,smoothstep(70000.0,112000.0,dist));
			gl_FragColor=vec4(shown(sea_air(way,dist/1000.0,col,L,u_cloud_flat,u_shadow_hour),u_exposure),1.0); }`
