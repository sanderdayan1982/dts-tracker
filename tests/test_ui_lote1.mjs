import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {consensusOf,localConsensus,releaseTime,releaseClock,upcoming,estimateOf,briefLines,estimateClosed,isActive,sharedConsensus} from '../assets/app.mjs';
import {pulseHTML} from '../assets/pulse.mjs';
import {copy} from '../assets/content.mjs';
const nfp={id:'nfp',reference_period:'2026-12',unit:'thousand_jobs',release_date:'2027-01-08',release_at:'2027-01-08T13:30:00Z',forecast:{point:47,range80:[-90,190],edge:'NONE'}};
test('typed consensus lives until the exact release instant',()=>{
  const v={value:60,source:'desk',captured_at:'2027-01-05T10:00:00Z',reference_period:'2026-12',unit:'thousand_jobs'};
  assert.ok(localConsensus(v,nfp,Date.parse('2027-01-08T13:29:00Z')));
  assert.equal(localConsensus(v,nfp,Date.parse('2027-01-08T13:30:00Z')),null);
  assert.equal(localConsensus({...v,captured_at:'2026-12-30T10:00:00Z'},nfp,Date.parse('2027-01-07T10:00:00Z')),null);
});
test('release clock is shown in New York and Malabo',()=>{
  assert.equal(releaseClock(nfp),'08:30 New York · 14:30 Malabo');
  assert.equal(releaseClock({release_date:'2027-01-08'}),'');
});
test('a release that has already happened is never the next one',()=>{
  const later={id:'cpi',release_at:'2027-01-13T13:30:00Z'},none={id:'pce',release_date:null};
  assert.deepEqual(upcoming([later,nfp,none],Date.parse('2027-01-02T00:00:00Z')).map(x=>x.id),['nfp','cpi']);
  assert.deepEqual(upcoming([later,nfp,none],Date.parse('2027-01-08T13:31:00Z')).map(x=>x.id),['cpi']);
  assert.ok(Number.isNaN(releaseTime(none)));
});
test('estimate and band belong to the same model',()=>{
  const p={model:'DTS_BRIDGE',point:80,range80:[60,100],mae:20};
  assert.equal(estimateOf({...nfp,published_estimate:p}),p);
  assert.deepEqual(estimateOf(nfp).range80,[-90,190]);assert.equal(estimateOf({...nfp,forecast:null}),null);
});
test('the desk reading marks its own numbers as EST and claims nothing against consensus',()=>{
  const con={value:60,reference_period:'2026-12',unit:'thousand_jobs',source:'x',captured_at:'2027-01-05T12:00:00Z',release_at:nfp.release_at};
  const text=briefLines(null,[{...nfp,consensus:con}],'en',Date.parse('2027-01-06T00:00:00Z')).map(l=>l.text).join(' ');
  assert.match(text,/Consensus 60 vs estimate 47 \(EST\)/);assert.match(text,/14:30 Malabo/);assert.match(text,/None is proven against market consensus/);
  assert.doesNotMatch(text,/demonstrated edge/i);assert.doesNotMatch(Object.values(copy.en).join(' '),/more pressure|less pressure/);
});
test('net customs show EST, gross receipts and payments',()=>{
  const x={id:'customs',theme:'trade',es:'a',en:'Customs net',kind:'pct',good:'none',state:'pressure_down',estimated:true,note_en:'n',reading_en:'r',monthly:[],
    fytd:{change:-36.3,real_change:null},mtd:{change:null,sessions:4},gross:{current_bn:79.6,change:-17},paid_back:{current_bn:21.1}};
  const html=pulseHTML({status:'OK',valid_until_utc:'2027-01-09T00:00:00Z',themes:{trade:{en:'External sector',feeds_en:'x'}},verdicts:{trade:{verdict:'relief',summary_en:'s'}},indicators:[x]},[],'en',Date.parse('2027-01-01T00:00:00Z'));
  assert.match(html,/−36\.3 % <span class="est">EST/);assert.match(html,/Received \(observed\): 79\.6/);assert.match(html,/Paid out by CBP \(observed\): 21\.1/);assert.match(html,/Lower amount than a year ago/);
});
test('the page has one language: English',()=>{
  const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
  assert.doesNotMatch(html,/langEs|Este panel/);assert.match(html,/<html lang="en">/);
});
test('the large figure is the one that decided the reading',()=>{
  const x={id:'corporate',theme:'growth',en:'Corporate',kind:'pct',good:'up',state:'stable',judged_on:'year12',year12:1.16,note_en:'n',reading_en:'r',monthly:[],fytd:{change:40.36,real_change:36.6},mtd:{change:null,sessions:4}};
  const html=pulseHTML({status:'OK',valid_until_utc:'2027-01-09T00:00:00Z',themes:{growth:{en:'Growth',feeds_en:'GDP'}},verdicts:{growth:{verdict:'neutral',summary_en:'s'}},indicators:[x]},[],'en',Date.parse('2027-01-01T00:00:00Z'));
  assert.match(html,/pulse-big">▲ \+1\.2 % real <span class="est">EST/);assert.match(html,/Fiscal YTD vs last year: \+40\.4 % \(not comparable\)/);
});

test('one release closes its own card and a shared consensus obeys the official hour',()=>{
  const card={...nfp,guard_at:nfp.release_at},at=Date.parse(nfp.release_at);
  assert.equal(estimateClosed(card,at-1),false);assert.equal(estimateClosed(card,at),true);
  assert.equal(estimateClosed({...card,guard_at:'2027-01-13T13:30:00Z'},at),false);
  const con={value:60,reference_period:'2026-12',unit:'thousand_jobs',source:'x',captured_at:'2027-01-05T12:00:00Z',release_at:'2027-01-08T15:00:00Z'};
  assert.equal(sharedConsensus(con,card,at-1),con);assert.equal(sharedConsensus(con,card,at),null);
  assert.equal(sharedConsensus({...con,release_at:'2027-01-11T13:30:00Z'},card,at-1),null);
  assert.equal(sharedConsensus(con,{...card,guard_at:'2027-01-06T13:30:00Z'},at-3600000),null);
});
test('an incomplete window is never shown as a percentage, and the official check is visible',()=>{
  const x={id:'corporate',theme:'growth',en:'Corporate',kind:'pct',good:'up',state:'incomplete',judged_on:'year12',year12:null,note_en:'n',reading_en:'INCOMPLETE WINDOW',monthly:[],fytd:{change:40.36,real_change:36.6},mtd:{change:null,sessions:4},
    official_check:{period_en:'Oct-Nov 2026',change:-37.01,daily_cash_change:-41.3}};
  const html=pulseHTML({status:'OK',valid_until_utc:'2027-01-09T00:00:00Z',coverage:{missing:['2026-09-15']},themes:{growth:{en:'Growth',feeds_en:'GDP'}},verdicts:{growth:{verdict:'neutral',summary_en:'s'}},indicators:[x]},[],'en',Date.parse('2027-01-01T00:00:00Z'));
  assert.match(html,/pulse-big"> INCOMPLETE/);assert.match(html,/1 missing/);assert.match(html,/Oct-Nov 2026: <b>−37\.0&nbsp;%/);assert.match(html,/same months: −41\.3&nbsp;%/);
});

test('a closed estimate leaves every count and headline but stays on its card',()=>{
  const card={...nfp,status:'RESEARCH_ESTIMATE',guard_at:nfp.release_at,forecast_valid_until:nfp.release_at,last:-6,dts_bridge:{status:'PRELIMINARY',point:78,edge:'NONE'}},at=Date.parse(nfp.release_at);
  const text=now=>briefLines(null,[card],'en',now,0,null).map(l=>l.text).join(' | ');
  assert.match(text(at-1000),/0 of 1/);assert.match(text(at),/0 of 0/);assert.doesNotMatch(text(at),/0 of 1/);
  assert.equal(isActive(card,at-1),true);assert.equal(isActive(card,at),false);
  // The per-card limit counts even when it is earlier than the release itself.
  assert.equal(isActive({...card,forecast_valid_until:'2027-01-06T13:30:00Z'},at-3600000),false);
  // A doubt about the date closes the estimate before the official day: the headline says so.
  assert.match(text.call(null,at-3600000),/simple reference/);
  assert.match(briefLines(null,[{...card,guard_at:'2027-01-06T13:30:00Z'}],'en',at-3600000,0,null).map(l=>l.text).join(' '),/estimate closed/);
});
test('missing sessions and lack of data are said in words',()=>{
  const x={id:'refunds',theme:'consumption',en:'Refunds',kind:'pct',good:'up',state:'better',judged_on:'fytd',note_en:'n',reading_en:'r',monthly:[],fytd:{change:32.7,real_change:null},mtd:{change:null,sessions:4},official_check:{period_en:'Oct-Nov 2026',change:5.65,daily_cash_change:null,sessions_missing:1}};
  const base={status:'OK',valid_until_utc:'2027-01-09T00:00:00Z',coverage:{missing:['2026-10-28']},themes:{consumption:{en:'C',feeds_en:'R'}},verdicts:{consumption:{verdict:'insufficient',summary_en:'s'}},indicators:[x]},now=Date.parse('2027-01-01T00:00:00Z');
  const html=pulseHTML(base,[],'en',now);assert.match(html,/not comparable \(DTS sessions missing: 1\)/);assert.match(html,/Insufficient data/);
  const full=pulseHTML({...base,indicators:[{...x,official_check:{...x.official_check,daily_cash_change:22.46,gap_bn:.65,prior_gap_bn:4.67,sessions_missing:0}}]},[],'en',now);
  assert.match(full,/Gap statement − cash: \+0\.7 USD bn \(\+4\.7 a year ago\)/);
});
test('the highlighted release shows no figure once its estimate is closed',async()=>{
  const {readFile}=await import('node:fs/promises');const src=await readFile(new URL('../assets/app.mjs',import.meta.url),'utf8');
  assert.match(src,/shown=estimateClosed\(next,now\)\?null:f/);assert.match(src,/f&&!shown\?e\(t\('closedShort'\)\)/);
});

test('every section reads the same consensus: typed first, then automatic, then none',()=>{
  const base={reference_period:'2026-12',unit:nfp.unit,captured_at:'2027-01-07T12:00:00Z',release_at:nfp.release_at};
  const card={...nfp,status:'RESEARCH_ESTIMATE',guard_at:nfp.release_at,consensus:{...base,value:60,source:'RadarNews'},typed_consensus:{...base,value:40,source:'desk'}};
  const at=Date.parse('2027-01-08T13:00:00Z'),end=Date.parse(nfp.release_at);
  const base2={status:'OK',valid_until_utc:'2027-01-20T00:00:00Z',themes:{labor:{en:'L',feeds_en:'R'}},verdicts:{labor:{verdict:'neutral',summary_en:'s'}},indicators:[{id:'dol',theme:'labor',en:'D',kind:'pct',good:'down',state:'stable',judged_on:'fytd',note_en:'n',reading_en:'r',monthly:[],fytd:{change:1,real_change:null},mtd:{change:null,sessions:4}}]};
  const brief=(c,now)=>briefLines(null,[c],'en',now,0,null).map(l=>l.text).join(' | ');
  const pulse=(c,now)=>pulseHTML(base2,[{...c,_consensus:consensusOf(c,now)}],'en',now);
  assert.deepEqual([consensusOf(card,at).value,consensusOf(card,at).origin],[40,'MANUAL']);
  assert.match(brief(card,at),/Consensus 40 vs estimate 47 \(EST\) · MANUAL consensus/);assert.match(pulse(card,at),/Consensus 40\.00 MANUAL/);
  const auto={...card,typed_consensus:undefined};
  assert.match(brief(auto,at),/Consensus 60 vs estimate 47 \(EST\) · AUTO consensus/);assert.match(pulse(auto,at),/Consensus 60\.00 AUTO/);
  for(const c of [card,auto]){assert.equal(consensusOf(c,end),null);assert.doesNotMatch(pulse(c,end),/Consensus (40|60)/);assert.doesNotMatch(brief(c,end),/Consensus (40|60)/);}
});
test('no section looks for a consensus on its own',async()=>{
  const {readFile}=await import('node:fs/promises'),read=f=>readFile(new URL('../assets/'+f,import.meta.url),'utf8');
  assert.doesNotMatch(await read('pulse.mjs'),/\.consensus\b/);
  const app=await read('app.mjs');assert.equal((app.match(/localConsensus\(|sharedConsensus\(/g)||[]).length,4);   // two definitions and consensusOf
});
