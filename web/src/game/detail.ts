// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The sea's detail: a tile of waves, as four numbers a texel. Pure, so that a
// worker can make it ahead of a flight (jobs.ts).

type Wave = [number, number, number, number] // its wavenumbers over the tile, its phase and its amplitude
export const DETAIL = 512 // texels a side

// Tileable, generated (no asset): RG = surface-normal
// slope of a periodic multi-wave heightfield, B = mid-scale noise, A = independent
// low noise. The ship's wake and bow wave (wake.ts) are broken up by B. Periodic by
// construction: integer wavenumbers only.
export function detail(): Uint8Array<ArrayBuffer> {
	const S=DETAIL, data=new Uint8Array(S*S*4);
	let seed=0x1234567;
	const rnd=()=>{ seed=(seed*1103515245+12345)&0x7fffffff; return seed/0x7fffffff; };
	const mkwaves=(K: number,fmax: number,red: number)=>{ const w: Wave[]=[]; for(let i=0;i<K;i++){ let fx=0,fz=0;
		while(fx===0&&fz===0){ fx=Math.round((rnd()*2-1)*fmax); fz=Math.round((rnd()*2-1)*fmax); }
		w.push([fx,fz,rnd()*Math.PI*2,(0.6+0.7*rnd())/Math.pow(Math.hypot(fx,fz),red)]); } return w; };
	// Dense, wind-directional spectrum: few modes read as plane-wave plaid, an
	// isotropic field as fingerprint swirls. Richness inside the tile is what
	// separates feature size from the repeat period.
	const band=(K: number,flo: number,fhi: number,red: number,dir: number,spread: number)=>{ const w: Wave[]=[]; for(let i=0;i<K;i++){
		const f=flo*Math.pow(fhi/flo,rnd());
		const th=dir+(rnd()+rnd()+rnd()-1.5)*spread;   // triangular-ish spread about the wind
		const fx=Math.round(f*Math.cos(th)), fz=Math.round(f*Math.sin(th));
		if(fx===0&&fz===0){ i--; continue; }
		w.push([fx,fz,rnd()*Math.PI*2,(0.6+0.7*rnd())/Math.pow(Math.hypot(fx,fz),red)]); } return w; };
	const WIND=0.29;   // the texture's own axis
	const H=band(170,3,40,1.15,WIND,0.9), B=band(26,6,24,1.0,WIND,1.4), A=mkwaves(8,3,1.0);
	// A wave's phase at a texel, x*fx+y*fz steps of the tile's 2π/S on from its own, is read from the tables of
	// those steps' cosines and sines by the angle sum: the wavenumbers are integers, so the step count is taken
	// modulo S. The texture comes out byte for byte as one cosine or sine per wave per texel made it, in a
	// sixteenth of the time (1.7 s of the flight's start).
	const T=Math.PI*2/S, M=S-1, cos=new Float64Array(S), sin=new Float64Array(S);
	for(let k=0;k<S;k++){ cos[k]=Math.cos(k*T); sin[k]=Math.sin(k*T); }
	const table=(w: Wave[])=>Float64Array.from(w.flatMap(([fx,fz,ph,am])=>[fx,fz,Math.cos(ph),Math.sin(ph),am]));   // each wave: its wavenumbers, its phase's cosine and sine, its amplitude
	const h=table(H), bt=table(B), at=table(A);
	// Two passes: accumulate raw fields, then normalise each channel to its own
	// max so nothing clips (clipped slopes read as ±45° wavelets and the whole
	// sea turns into Fresnel mirror). Decoded range is ±1; the shader weights
	// bring typical slopes to realistic ~0.1-0.2.
	const raw=new Float32Array(S*S*4); const mx=[1e-6,1e-6,1e-6,1e-6];
	for(let y=0;y<S;y++) for(let x=0;x<S;x++){
		let gx=0,gz=0,b=0,a=0;
		for(let i=0;i<h.length;i+=5){ const fx=h[i], fz=h[i+1], k=(x*fx+y*fz)&M, c=(cos[k]*h[i+2]-sin[k]*h[i+3])*h[i+4]; gx+=fx*c; gz+=fz*c; }
		for(let i=0;i<bt.length;i+=5){ const k=(x*bt[i]+y*bt[i+1])&M; b+=bt[i+4]*(sin[k]*bt[i+2]+cos[k]*bt[i+3]); }
		for(let i=0;i<at.length;i+=5){ const k=(x*at[i]+y*at[i+1])&M; a+=at[i+4]*(sin[k]*at[i+2]+cos[k]*at[i+3]); }
		const o=(y*S+x)*4; raw[o]=gx; raw[o+1]=gz; raw[o+2]=b; raw[o+3]=a;
		for(let k=0;k<4;k++) mx[k]=Math.max(mx[k],Math.abs(raw[o+k]));
	}
	for(let i=0;i<S*S;i++) for(let k=0;k<4;k++)
		data[i*4+k]=Math.round(127.5+raw[i*4+k]/mx[k]*127.4);
	return data;
}
