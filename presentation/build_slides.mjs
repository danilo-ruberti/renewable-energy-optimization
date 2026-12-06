import fs from 'node:fs/promises';
import { makeSpeakerNotesParagraphs } from '/Users/daniloruberti/.codex/plugins/cache/openai-primary-runtime/presentations/26.1205.12249/skills/presentations/container_tools/artifact_tool_utils.mjs';
const ROOT='/Users/daniloruberti/Desktop/OptimizationProjet';
const C={navy:'#132B3A',teal:'#167D8D',orange:'#C16B36',gray:'#52636D',light:'#E5ECEF',white:'#FFFFFF',pale:'#F3F6F7'};
const base='https://canvas.uchicago.edu/courses/73390';
export const schedule=[30,60,60,90,60,60,60,90,60,90,90,60,30];
export function text(slide,name,value,x,y,w,h,size=18,color=C.navy,bold=false){
 const s=slide.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});
 s.text=value;s.text.style={typeface:'Arial',fontSize:`${size}pt`,color,bold,verticalAlignment:'top',autoFit:'none',insets:0};return s;
}
function rect(slide,name,x,y,w,h,fill=C.pale){return slide.shapes.add({name,geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:'none',width:0}});}
function table(slide,values,x,y,w,h,widths,size=17){
 const t=slide.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,columnWidths:widths,values});
 t.borders.assign({style:'solid',fill:C.light,width:1});
 for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){
  const cell=t.getCell(r,c);cell.fill=r===0?C.navy:(r%2?C.white:C.pale);
  cell.text.style={typeface:'Arial',fontSize:`${size}pt`,color:r===0?C.white:C.navy,bold:r===0,verticalAlignment:'middle',alignment:c===0?'left':'right',insets:10};
 }return t;
}
function chart(slide,type,categories,series,pos,unit,{max,labels=false,stacked=false,legend=true,format='0.0'}={}){
 return slide.charts.add(type,{position:pos,categories,series,
  hasLegend:legend,legend:{position:'top',overlay:false,textStyle:{typeface:'Arial',fontSize:'14pt'}},
  chartFill:C.white,plotAreaFill:C.white,
  barOptions:{direction:'column',grouping:stacked?'stacked':'clustered',gapWidth:100},
  xAxis:{textStyle:{typeface:'Arial',fontSize:'14pt',color:C.gray},title:{text:type==='line'?'Hour beginning, fixed CST':'',textStyle:{typeface:'Arial',fontSize:'14pt'}}},
  yAxis:{min:0,...(max?{max}:{}),numberFormatCode:format,title:{text:unit,textStyle:{typeface:'Arial',fontSize:'14pt'}},textStyle:{typeface:'Arial',fontSize:'14pt'},majorGridlines:{style:'solid',fill:C.light,width:1}},
  dataLabels:{showValue:labels,position:'outEnd',numberFormatCode:format,textStyle:{typeface:'Arial',fontSize:'14pt'}}});
}
function pair(slide,leftHeading,leftBody,rightHeading,rightBody){
 text(slide,'Panel heading',leftHeading,64,205,530,45,24,C.teal,true);text(slide,'Body',leftBody,64,275,530,295,22);
 text(slide,'Panel heading',rightHeading,686,205,530,45,24,C.teal,true);text(slide,'Body',rightBody,686,275,530,295,22);
}
function header(p,i,title,subtitle,source,cues,sources){
 const s=p.slides.add({width:1280,height:720});s.background.fill=C.white;
 text(s,'Title',title,64,46,1150,60,32,C.navy,true);
 if(subtitle)text(s,'Subtitle',subtitle,64,122,1150,64,18,C.gray);
 text(s,'Source footer',source,64,668,1060,34,10,C.gray);
 text(s,'Page number',String(i+1),1178,668,40,24,10,C.gray);
 s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:[...(i<13?[`Target speaking time: ${schedule[i]} seconds. Presenter assignment remains open.`]:['Technical appendix, use during questions.']),...cues],sources});
 return s;
}
export async function buildBatch({presentation,input}){
 const D=JSON.parse(await fs.readFile(ROOT+'/presentation/presentation_data.json','utf8'));
 const S=D.summary,RP=S.training.training_RP,EEV=S.training.training_EEV,E=S.full_day_evaluations,K=D.capacities;
 const f=(n,d=2)=>Number(n).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
 presentation.theme.defaultFont='Arial';
 const loc=x=>ROOT+'/'+x;
 for(let i=input.start;i<input.end;i++){
 let s;
 switch(i){
 case 0:
  s=presentation.slides.add({width:1280,height:720});s.background.fill=C.navy;
  text(s,'Title','Planning a renewable\nenergy portfolio\nunder uncertainty',70,120,1110,250,44,C.white,true);
  text(s,'Subtitle','Historical Texas/ERCOT case study',74,415,1050,50,24,'#A9D7DA');
  text(s,'Team','Noah Tan and Danilo Ruberti\nGroup 10, ADSP 32013 IP01',74,520,1000,80,20,C.white);
  const date=text(s,'Date','December 8, 2026',74,630,1000,35,16,'#A9D7DA');date.text.italic=true;
  s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:['30 seconds. Ask: what capacity should a planner buy when tomorrow’s wind, sun and demand vary? We compare investment decisions, then test them on weather the model did not use for training.','This is a hypothetical scaled portfolio using public historical inputs. Both team members should present. Decide the split together.'],sources:[base+'/assignments/925864',loc('docs/Historical_Methods.md')]});
  break;
 case 1:
  s=header(presentation,i,'How much backup does an average day hide?','Choose a shared capacity portfolio before daily conditions unfold','Source: Group 10 historical capacity-planning study',['The decision happens before weather is known. Hourly operations adapt afterward. Distinguish investment uncertainty from the solver’s ability to find an optimum.','The headline VSS compares against a deliberately simple average-day method. The gas-only benchmark provides a stronger check on the practical recommendation.'],[loc('results/ercot/summary.json'),loc('energy/model.py')]);
  pair(s,'Planning decision','Solar and wind capacity\nGas backup capacity\nBattery power and stored energy','Research design','100 MW training peak\n730 training days, 2022–2023\n366 evaluation days, 2024');
  text(s,'Implication','Retaining variability changes backup needs. Technology choices still depend on prices and policy.',64,586,1140,62,22,C.teal,true);break;
 case 2:
  s=header(presentation,i,'Historical data and modeled renewable availability','The 2024 weather year stays outside capacity selection','Source: EIA-930, Open-Meteo ERA5, pvlib, IEA reference turbine',['EIA reports hour-ending demand. Match it to preceding-hour radiation. Average endpoint wind and temperature and evaluate solar position at the interval midpoint.','Use fixed UTC minus six for 24-hour days and fetch boundary hours. Fit demand scaling only on training years.','Resource factors are engineering estimates from reanalysis, not measured output from actual plants. Costs use a later common investment vintage, so this is a weather holdout rather than an historical investment backtest.'],['https://www.eia.gov/electricity/930-content/about.html','https://open-meteo.com/en/docs/historical-weather-api','https://natlabrockies.github.io/turbine-models/IEA_3.4MW_130_RWT.html',loc('data/processed/preprocessing.json')]);
  table(s,[['Input','Scope','Conversion'],['Demand','ERCO balancing authority','Training peak scales to 100 MW'],['Solar','Central Texas, 30.27°, −97.74°','pvlib tracking PV and inverter'],['Wind','West Texas, 32.45°, −100.00°','Published IEA onshore power curve'],['Time','2022–2024, complete local years','UTC intervals, fixed CST days']],64,205,1150,330,[210,410,530],17);
  for(let r=0;r<5;r++)for(let c=1;c<3;c++)s.tables.items[0].getCell(r,c).text.alignment='left';
  text(s,'Interpretation','Two resource sites represent a hypothetical portfolio. Network limits and existing ERCOT generation remain outside the model.',64,572,1140,70,20,C.gray);break;
 case 3:
  s=header(presentation,i,'Shared investment with daily operating decisions','Continuous capacities and scenario-specific hourly dispatch','Source: Group 10 formulation and implementation',['This is an LP, not an integer program. Capacities are continuous. Every daily scenario sees the same five investment decisions.','Charge and discharge have separate continuous nonnegative variables. Positive losses and throughput cost discourage simultaneous cycling, which we check.','Perfect foresight applies only to recourse within each observed day. Independent cyclic days cannot shift stored energy across days.'],[loc('energy/model.py'),loc('notebooks/ERCOT_Historical_Study.ipynb')]);
  text(s,'Objective','Minimize annualized investment + expected annual operation + shortage penalties',64,205,1140,85,26,C.teal,true);
  pair(s,'First stage','Choose solar, wind and gas MW\nChoose battery MW and MWh\nRespect the investment budget','Daily recourse','Balance hourly energy\nLimit output by weather and capacity\nTrack storage efficiency and SOC');
  const modelShapes=s.shapes.items; modelShapes[5].position={left:64,top:325,width:530,height:45}; modelShapes[6].position={left:64,top:389,width:530,height:170}; modelShapes[7].position={left:686,top:325,width:530,height:45}; modelShapes[8].position={left:686,top:389,width:530,height:170};
  text(s,'Boundary','Every day starts and ends at 50% battery SOC. Battery duration stays within 2–10 hours.',64,593,1150,50,18,C.gray);break;
 case 4:
  s=header(presentation,i,'Sourced costs and economic assumptions','National ATB benchmarks, 2026 projection, real 2023 dollars','Source: ATB 2025 v2, EIA Texas electric-power gas prices, Group 10 assumptions',['Use ATB overnight costs with our own annual capital recovery. Do not also add ATB construction financing. Costs exclude tax credits and regional grid connection costs.','Battery cost is power cost times MW plus energy cost times MWh. Fit the two components to published durations rather than count a full battery system twice.','Gas fuel uses 2023 Texas $2.65/Mcf divided by an assumed 1.036 MMBtu/Mcf, then ATB heat rate and variable O&M. Budget, discount rate, lifetimes and VOLL are choices for this study.'],['https://atb.nlr.gov/electricity/2025/data','https://www.eia.gov/dnav/ng/hist/n3045tx3a.htm',loc('config/ercot_assumptions.json')]);
  table(s,[['Investment component','Overnight cost'],['Solar, per MWac','$1.193M'],['Wind, per MW','$1.624M'],['Gas backup, per MW','$1.099M'],['Battery power, per MW','$0.351M'],['Battery energy, per MWh','$0.211M']],64,205,620,375,[400,220],17);
  text(s,'Panel heading','Study assumptions',744,205,460,40,23,C.teal,true);
  text(s,'Body','$400M investment budget\n5% real discount rate\n30-year generation life\n15-year battery life\n85% battery round-trip efficiency\n$10,000/MWh shortage penalty',744,268,470,310,19);
  text(s,'Qualification','These are research assumptions and national cost benchmarks, not regional project quotes.',64,603,1150,40,17,C.gray);break;
 case 5:
  s=header(presentation,i,'VSS evaluates the average plan on variable conditions','Use identical original scenarios for RP and EEV','Source: Group 10 RP, EV and EEV implementation',['RP is the recourse problem with shared capacity decisions. EV solves the probability-weighted average 24-hour input profile.','Fix solar, wind, gas, battery power and battery energy from EV. Reoptimize only dispatch on the original daily scenarios to obtain EEV.','VSS uses EEV minus RP. Subtracting the average-profile EV objective would answer a different question. Annual investment is counted once.'],[loc('energy/model.py'),loc('results/ercot/summary.json')]);
  const cols=[['RP','Optimize across all\n730 training days'],['EV','Optimize one\nweighted average day'],['EEV','Fix all EV capacities\nEvaluate all 730 days']];
  cols.forEach((a,j)=>{const x=64+j*390;rect(s,'Policy panel',x,223,360,225);text(s,'Panel heading',a[0],x+20,244,320,45,28,C.teal,true);text(s,'Policy definition',a[1],x+20,319,320,100,22);});
  text(s,'Equation','VSS = cost(EEV) − cost(RP)',64,502,1150,65,32,C.navy,true);
  text(s,'Caveat','The average-profile objective is $22.00M/year. Its realized training cost is much higher.',64,591,1150,50,20,C.gray);break;
 case 6:
  s=header(presentation,i,'The average plan buys too little backup','Both policies choose capacities for the same scaled demand shape','Source: Group 10, full 2022–2023 training solve',['EV builds more wind because mean wind availability looks dependable on a smoothed average day. It buys about 30 MW gas, compared with almost 89 MW in RP.','The baseline economics select no battery in RP. Do not add storage just to make the project narrative more attractive. Sensitivities show when it enters.'],[loc('results/ercot/capacities.csv')]);
  chart(s,'bar',['Solar','Wind','Gas','Battery power'],[{name:'Stochastic RP',values:[K.stochastic_RP.solar_mw,K.stochastic_RP.wind_mw,K.stochastic_RP.gas_mw,0],fill:C.teal},{name:'Average EV',values:[K.average_EV.solar_mw,K.average_EV.wind_mw,K.average_EV.gas_mw,K.average_EV.battery_power_mw],fill:C.orange}],{left:54,top:205,width:860,height:410},'Installed power (MW)',{max:100,labels:true});
  text(s,'Panel heading','Backup capacity',954,236,260,45,22,C.teal,true);text(s,'Backup values','88.92 MW RP\n30.42 MW EV',954,311,260,100,25,C.navy,true);
  text(s,'Storage units','Battery energy:\nRP 0 MWh\nEV 1.48 MWh',954,455,260,120,20,C.gray);break;
 case 7:
  s=header(presentation,i,'Shortage penalties drive the large training VSS','The comparator’s annual unserved energy reaches 63,005 MWh','Source: Group 10, 2022–2023 training costs and fixed-policy evaluation',['Explain that most of EEV’s $652M cost is a $630M shortage penalty. This is a severe reliability failure of average-day planning under this model.','RP costs $26.41M/year and sheds only 8.64 MWh. VSS is $625.96M/year, or 95.95% of EEV. It depends strongly on the $10,000/MWh assumed penalty.','Avoid presenting this as a market forecast, the value of renewables, or savings versus gas-only. The next benchmark slide tests a stronger policy.'],[loc('results/ercot/training_costs.csv'),loc('results/ercot/summary.json')]);
  chart(s,'bar',['RP','EEV'],[{name:'Capital + fixed O&M',values:[RP.annual_investment_usd/1e6,EEV.annual_investment_usd/1e6],fill:C.navy},{name:'Gas + other operation',values:[(RP.annual_operation_usd-RP.annual_shortage_penalty_usd)/1e6,(EEV.annual_operation_usd-EEV.annual_shortage_penalty_usd)/1e6],fill:C.teal},{name:'Shortage penalty',values:[RP.annual_shortage_penalty_usd/1e6,EEV.annual_shortage_penalty_usd/1e6],fill:C.orange}],{left:54,top:205,width:780,height:410},'Annual cost (million 2023 USD)',{max:700,stacked:true});
  text(s,'Annual cost totals','Annual costs: RP $26.41M, EEV $652.36M',64,614,760,35,18,C.gray);
  text(s,'VSS value','$625.96M',906,230,310,65,35,C.teal,true);text(s,'VSS label','VSS per year\n95.95% of EEV',906,313,310,95,23);
  text(s,'Shortage contrast','Unserved energy:\nRP 8.64 MWh/year\nEEV 63,004.71 MWh/year',906,462,310,125,20,C.gray);break;
 case 8:
  s=header(presentation,i,'The stress day exposes the backup requirement','Stochastic RP dispatch on an actual day with the largest net-load hour','Source: Group 10 dispatch, August 9, 2023, fixed Central Standard Time',['This is an observed training-day resource profile, with dispatch optimized by the model. It is not actual ERCOT generation.','Gas fills the large residual when renewable availability cannot meet the evening load. The small shortage reflects an economic tradeoff against capacity cost under VOLL.','The baseline chooses no battery, so charge, discharge and SOC remain zero. Storage operation appears when the renewable target is high.'],[loc('results/ercot/RP_gas.csv'),loc('results/ercot/RP_unserved.csv'),loc('data/processed/ercot_hourly.csv')]);
  const day=D.dispatch[1];
  chart(s,'line',Array.from({length:24},(_,i)=>String(i)),[{name:'Demand',values:day.demand,line:{style:'solid',fill:C.navy,width:3},marker:{symbol:'none'}},{name:'Gas',values:day.gas,line:{style:'solid',fill:C.orange,width:3},marker:{symbol:'none'}},{name:'Solar',values:day.solar,line:{style:'solid',fill:'#B39325',width:2},marker:{symbol:'none'}},{name:'Wind',values:day.wind,line:{style:'solid',fill:C.teal,width:2},marker:{symbol:'none'}}],{left:55,top:205,width:1148,height:390},'Hourly power (MW)',{max:105});
  text(s,'Caption','Daily perfect-foresight recourse. No battery in the baseline. Demand peaks near the renewable shortfall.',64,613,1150,40,18,C.gray);break;
 case 9:
  s=header(presentation,i,'Gas-only is slightly cheaper in the 2024 holdout','A stronger benchmark limits the economic conclusion','Source: Group 10, fixed-capacity evaluation on all 366 days of 2024',['Both investment policies stay fixed when evaluated on 2024. The gas-only benchmark uses the 100 MW training peak, not the holdout peak.','The stochastic plan costs about $19,210 more than gas-only in 2024, about 0.07%. It also sheds more load. This is an important boundary on our conclusion.','The stochastic plan is optimal for the training distribution. The training advantage over gas-only is about $520,471/year, but it does not guarantee a holdout advantage.','The $761.92M holdout difference versus EV is an out-of-sample policy difference, not VSS.'],[loc('results/ercot/full_day_evaluations.csv'),loc('results/ercot/summary.json')]);
  table(s,[['Fixed investment policy','2024 cost ($M)','Unserved (MWh)'],['Stochastic RP',f(E.holdout_2024_stochastic.annual_total_usd/1e6,3),f(E.holdout_2024_stochastic.annual_unserved_mwh)],['Average EV',f(E.holdout_2024_average.annual_total_usd/1e6,3),f(E.holdout_2024_average.annual_unserved_mwh)],['100 MW gas-only',f(E.holdout_2024_gas_only.annual_total_usd/1e6,3),f(E.holdout_2024_gas_only.annual_unserved_mwh,3)]],64,218,1150,290,[530,310,310],22);
  text(s,'Finding','The stochastic portfolio performs well against averaging. One holdout year does not establish superiority over conventional supply.',64,556,1140,85,24,C.teal,true);break;
 case 10:
  s=header(presentation,i,'Policy targets and fuel prices change the portfolio','Reoptimize the complete training model for each sensitivity setting','Source: Group 10 full-data sensitivity experiments',['At the 80% renewable share target, storage enters at 14.16 MW and 51.07 MWh. Annual cost rises to $34.74M, with 19.71 MWh/year unserved.','Define the renewable denominator: one minus gas energy divided by served demand. The weighted target does not require the same share in each hour or in holdout 2024.','At $4 and $6/MMBtu fuel, the optimized renewable share reaches 49.89% and 63.21%. A 50% battery capital-cost reduction produces only a small battery in the baseline.','A rising renewable target does not guarantee less unserved energy because the LP prices shortages. Check reliability alongside the share.'],[loc('results/ercot/sensitivities.csv'),loc('energy/model.py')]);
  const targets=D.sensitivity.filter(x=>x.experiment==='renewable_share');
  chart(s,'bar',['40%','60%','80%'],[{name:'Stochastic annual cost',values:targets.map(x=>x.RP_usd_per_year/1e6),fill:C.teal}],{left:54,top:220,width:720,height:390},'Annual cost (million 2023 USD)',{max:40,labels:true,legend:false,format:'0.00'});
  text(s,'Panel heading','At the 80% target',836,220,380,45,24,C.teal,true);text(s,'Storage result','14.16 MW battery\n51.07 MWh stored energy\n19.71 MWh/year unserved',836,288,380,140,22);
  text(s,'Fuel sensitivity','Renewable share at higher fuel:\n$4/MMBtu: 49.89%\n$6/MMBtu: 63.21%',836,468,380,130,20,C.gray);break;
 case 11:
  s=header(presentation,i,'Validation supports the calculation, within the model','Numerical accuracy does not remove economic or physical assumptions','Source: Group 10 feasibility, objective and benchmark checks',['Independent checks recompute balances, SOC transitions, boundary conditions, bounds, budget and objective. We check RP no larger than EEV and fixed investment capacities.','The 28-day compressed policy costs 5.41% more when evaluated on every training day, so we retain all 730 days for the primary result.','Important omissions include transmission, outages, reserves, unit commitment and ramping. One holdout year cannot establish future reliability.'],[loc('results/ercot/validation.csv'),loc('results/ercot/scenario_compression_check.json'),loc('scripts/check_ercot_model.py')]);
  pair(s,'Checks passed','Energy-balance residual < 3 × 10⁻¹⁴ MW\nNo simultaneous charge/discharge\nCosts recompute from dispatch\nSmall cases match hand calculations','Scope limits','Perfect foresight within each day\nCyclic daily storage\nNo network or outage model\nOne held-out weather year');
  text(s,'Scenario result','A compressed 28-day policy costs 5.41% more on all training days. The primary solve uses every day.',64,593,1150,55,20,C.teal,true);break;
 case 12:
  s=header(presentation,i,'Plan for variability and test the benchmark','The preferred portfolio depends on costs, policy and the weather sample','Source: Group 10 historical study and limitations',['Close with the modeling lesson: averaging renewable availability can disguise the investment needed during low-renewable or high-demand hours.','The large VSS is conditional on the comparator and penalty. The gas-only holdout result makes the conclusion more credible and narrower.','Before applying the portfolio to a real decision, extend outage/network modeling, examine more weather years and calibrate local project costs and reliability requirements.'],[loc('docs/Historical_Results.md')]);
  text(s,'Takeaway','Average conditions can conceal capacity shortfalls',64,235,1140,100,33,C.teal,true);
  text(s,'Implication','Use variable daily scenarios when choosing backup.\nEvaluate fixed policies on unseen weather.\nCompare costs and unserved energy with a credible benchmark.',64,370,1140,180,26);
  text(s,'Closing qualification','This study supports a planning method. The baseline result is conditional on its stated assumptions.',64,593,1150,50,20,C.gray);break;
 case 13:
  s=header(presentation,i,'Appendix: objective and operating constraints','First-stage capacities x = (solar MW, wind MW, gas MW, battery MW, battery MWh)','Source: Group 10 model, units and annualization',['Each training-day probability is 1/730, multiplied by 365 days to represent an average non-leap year. The holdout uses 366 days.','CRF = r/[1 − (1+r)^(-L)]. Initial SOC is half the installed battery energy and each scenario closes cyclically.','The share constraint can permit some demand shedding. Always present shortages alongside renewable share.'],[loc('energy/model.py'),loc('docs/Historical_Methods.md')]);
  text(s,'Objective equation','min  Σⱼ (OCCⱼ × CRFⱼ + FOMⱼ)xⱼ + 365 Σₛ pₛ Σₜ Δt [cᵍgₛₜ + VOLL uₛₜ + cᵇ(chₛₜ + disₛₜ)]',64,206,1145,86,22,C.teal,true);
  text(s,'Constraint equations','Solar ≤ availability × solar MW       Wind ≤ availability × wind MW\nGas ≤ gas MW       Charge, discharge ≤ battery MW       0 ≤ SOC ≤ battery MWh\nSolar + wind + gas + discharge − charge + unserved = demand\nSOC(t+1) = SOC(t) + Δt[ηᶜ charge(t) − discharge(t)/ηᵈ]\nSOC(0) = SOC(24) = 0.5 × battery MWh       OCCᵀx ≤ budget\n2 × battery MW ≤ battery MWh ≤ 10 × battery MW',64,325,1145,280,21);
  text(s,'Renewable constraint','Optional share r: weighted gas energy ≤ (1 − r) × weighted served demand',64,579,1145,45,19,C.teal);
  break;
 case 14:
  s=header(presentation,i,'Appendix: all ten sensitivity cases','RP uses every training day. Costs in million 2023 USD per year','Source: Group 10 full-data sensitivity experiments',['Gas fuel baseline is approximately $2.56/MMBtu before heat rate and variable O&M. The gas-price experiments replace the fuel component only.','Battery capital-cost sweeps leave fixed O&M unchanged. All runs share the same data and capacity domain.','Refer to the saved CSV for precise EEV, VSS and capacity values.'],[loc('results/ercot/sensitivities.csv'),loc('config/ercot_assumptions.json')]);
  const names={battery_cost_multiplier:'Battery capex ×',renewable_share:'Renewable share',value_of_lost_load:'VOLL $/MWh',gas_fuel_usd_per_mmbtu:'Gas $/MMBtu'};
  table(s,[['Change','Setting','RP cost ($M)','Renewable %','Battery MWh','Unserved MWh'],...D.sensitivity.map(x=>[names[x.experiment],String(x.setting),f(x.RP_usd_per_year/1e6,3),f(x.RP_renewable_share*100),f(x.battery_energy_mwh),f(x.RP_unserved_mwh)])],64,208,1150,420,[265,115,190,190,190,200],16);
  break;
 case 15:
  s=header(presentation,i,'Appendix: sources and GenAI assistance','Source snapshots, exact filters and hashes accompany the project','Source: public data providers and the Group 10 reproducibility record',['Open the methods document for conversion details and the cost ledger for selected ATB rows. We distinguish measured demand from modeled generation factors.','OpenAI Codex assisted with source research, code, documentation, validation and presentation preparation on December 6, 2026. Team members should verify and understand the formulation and results before presenting.'],['https://www.eia.gov/electricity/930-content/about.html','https://open-meteo.com/en/docs/historical-weather-api','https://atb.nlr.gov/electricity/2025/data','https://natlabrockies.github.io/turbine-models/IEA_3.4MW_130_RWT.html','https://pvlib-python.readthedocs.io/en/v0.14.0/','https://www.cvxpy.org/','https://highs.dev/',loc('results/ercot/run_provenance.json')]);
  text(s,'Sources list','EIA-930: ERCO hourly demand, 2022–2024\nOpen-Meteo ERA5: two Texas weather sites and boundary hours\nATB 2025 v2: Moderate, R&D, 2026 projection, real 2023 USD\nIEA 3.4 MW reference turbine: published onshore power curve\npvlib 0.14.0: modeled solar output\nCVXPY 1.7.5 and HiGHS 1.15.1: linear optimization',64,211,1145,294,22);
  rect(s,'GenAI disclosure background',64,538,1150,90);
  text(s,'GenAI disclosure','OpenAI Codex assisted with research, coding, checks and presentation preparation on December 6, 2026. The team remains responsible for its submitted work.',82,551,1110,70,18,C.gray);break;
 case 16:
  s=header(presentation,i,'Appendix: reproduce and review the package','The project includes local snapshots and an executable notebook','Source: Group 10 project structure and course submission requirements',['The default main.py run uses the historical pipeline. The --synthetic option preserves the original demonstration. Normal historical reruns use cached data.','Select the project virtual environment, run all notebook cells and inspect the output paths. The model is a direct LP solve, with exact batches for independent fixed-policy daily evaluation.','Both members need to rehearse and explain the assumptions. The speaking split remains open. The final course package also needs the notebook, code/data or loading instructions, requirements, sources and GenAI references. This workflow submits nothing.'],[loc('README.md'),loc('requirements-lock.txt'),base+'/assignments/925864']);
  pair(s,'Repeatable workflow','Run main.py for historical results\nRun all historical notebook cells\nInspect tables and residual checks\nReview assumptions and source hashes','Saved outputs','results/ercot: tables and dispatch\nfigures/ercot: visual results\nconfig: economic assumptions\nrequirements-lock.txt: versions');
  text(s,'Environment','Python 3.13.0    CVXPY 1.7.5    HiGHS 1.15.1    pvlib 0.14.0',64,600,1150,40,18,C.gray);break;
 }
 }
 return {slideCount:presentation.slides.items.length,range:[input.start,input.end]};
}
