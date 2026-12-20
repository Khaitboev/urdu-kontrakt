// Yagona hisob-kitob yadrosining brauzerdagi nusxasi. Asl qoidalar: app/calc.py.
// Ikkalasi tests/calc_cases.json dagi bir xil misollar bilan tekshiriladi (tests/test_calc.py).
const UC=(()=>{
 const EXCLUDED='Noto‘g‘ri',NOT_CONTRACT=['Kredit','Boshqa'],OLD_PERIOD='Avvalgi yil',MILESTONES=[25,50,75,100];
 const isValid=p=>p.status!==EXCLUDED,isCounted=p=>isValid(p)&&!NOT_CONTRACT.includes(p.kind);
 function paidSums(ps){const o={cur:0,old:0,credit:0};for(const p of ps){if(!isValid(p))continue;if(p.kind==='Kredit')o.credit+=p.amount;if(isCounted(p))o[p.period===OLD_PERIOD?'old':'cur']+=p.amount}return o}
 const milestoneTarget=(amount,p)=>Math.ceil(amount*p/100),milestoneDebt=(amount,cur,p)=>Math.max(0,milestoneTarget(amount,p)-cur);
 const contractState=d=>d>0?'Qarzdor':d<0?'Haqdor':'To‘liq to‘langan';
 function figures(c,cur=0,old=0){const amount=c.amount||0,o=c.old||0,opening=c.opening||0,prior=(c.priorYears||[0,0,0,0]).map(x=>x||0),priorTotal=prior.reduce((a,b)=>a+b,0),
  // davr boshi qoldig'i (2022 gacha) — Sheets'dagidek to'lov emas: musbat — shartnomaga, manfiy — faqat qarzdan
  totalContract=priorTotal+amount+Math.max(opening,0),openingPaid=priorTotal-(o-opening),totalPaid=openingPaid+cur+old,signedDebt=totalContract-totalPaid+Math.min(opening,0),ms={};
  for(const p of MILESTONES)ms[p]=milestoneDebt(amount,cur,p);
  return {amount,old:o,opening,prior,priorTotal,curPaid:cur,oldPaid:old,totalContract,openingPaid,totalPaid,signedDebt,state:contractState(signedDebt),
   balance:Math.max(0,amount-cur),oldBalance:Math.max(0,o-old),over:Math.max(0,cur-amount),percent:totalContract?totalPaid/totalContract*100:0,milestones:ms}}
 function billing(c){const net=c.dt-c.kt+c.reference+c.refund-c.credit;return {debt:net,dt3:Math.max(net,0),kt3:Math.max(-net,0),percent:c.reference?100*(c.reference-net)/c.reference:0}}
 return {EXCLUDED,NOT_CONTRACT,MILESTONES,isValid,isCounted,paidSums,milestoneTarget,milestoneDebt,contractState,figures,billing};
})();
if(typeof module!=='undefined')module.exports=UC;
