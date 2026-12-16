import {useEffect,useRef,useState,type FormEvent} from "react";
import {createRoot} from "react-dom/client";
import {init,use} from "echarts/core";
import {BarChart,LineChart,PieChart} from "echarts/charts";
import {GridComponent,TooltipComponent} from "echarts/components";
import {CanvasRenderer} from "echarts/renderers";
import "./style.css";

use([BarChart, LineChart, PieChart, GridComponent, TooltipComponent, CanvasRenderer]);

type Row = {listing_id:string; brand:string; model:string; trim:string; year:number; mileage_km:number; province:string; price_vnd:number; listing_status:string} & Record<string,string|number|null>;
type Point = {name:string;value:number};
type Market = {meta:Record<string,string>;options:Record<string,string[]>;metrics:Record<string,number|null>;charts:Record<string,Point[]>};
type Page = {rows:Row[];total:number;page:number};
type Comparison = {count:number;reason?:string;q1?:number;median?:number;q3?:number;difference?:number;position?:string;rows?:Row[]};
type Prediction = {price:number;version:string;base:number;shap:[string,number][];market:Comparison};
type Job = {id:string;kind:string;mode:string;state:string;stage:string;created:string;seconds:number;detail:Record<string,unknown>};
type Registry = {active:string;models:{version:string;metrics:Record<string,number>;created:string}[]};

const nav = [["dashboard","Tổng quan"],["compare","Định giá tham khảo"],["predict","Dự đoán AI"],["listings","Bộ dữ liệu"],["pipeline","Data Pipeline"],["models","Quản lý model"]];
const names:Record<string,string> = {brand:"Hãng xe",model:"Dòng xe",trim:"Phiên bản",province:"Tỉnh thành",year:"Năm sản xuất",condition:"Tình trạng xe",listing_status:"Trạng thái tin",body_type:"Kiểu thân xe",price:"Khoảng giá (triệu ₫)",mileage:"Số km đã đi",quality:"Mức độ đầy đủ của dữ liệu"};
const status:Record<string,string> = {listed:"Đang rao",sold:"Đã bán",unverified:"Chưa xác minh",waiting:"Đang chờ",listings:"Thu thập danh sách",details:"Thu thập chi tiết",preprocess:"Tiền xử lý",validation:"Kiểm tra dữ liệu",finished:"Hoàn tất",training:"Huấn luyện",evaluation:"Đánh giá",queued:"Đang chờ",running:"Đang chạy",done:"Hoàn tất",failed:"Thất bại",crawl:"Thu thập",import:"Nhập CSV",train:"Huấn luyện"};
status.cancelled = "Đã dừng";
type Progress = {done:number;total:number;success:number};
type FlowStep = {id:string;title:string;description:string;counter?:string;unit?:string;success?:string};
const flow:FlowStep[] = [
  {id:"listings", title:"Thu thập danh sách", description:"Đọc các trang Bonbanh và lấy mã tin.", counter:"pages", unit:"trang", success:"tin duy nhất"},
  {id:"details", title:"Thu thập chi tiết", description:"Đọc giá, số km và thông số từng xe.", counter:"details", unit:"tin", success:"tin đủ thông tin"},
  {id:"preprocess", title:"Tiền xử lý", description:"Ghép danh sách với chi tiết và chuẩn hóa dữ liệu."},
  {id:"validation", title:"Kiểm tra dữ liệu", description:"Kiểm tra mã tin, trạng thái và các trường cần thiết."},
  {id:"publish", title:"Cập nhật dashboard", description:"Lưu dữ liệu và lịch sử thay đổi vào PostgreSQL."},
];
const flowIcons:Record<string,string> = {
  source:"M3 7h18v14H3z M3 11h18 M7 9h.01 M10 9h.01 M12 17h5 M7 17h1",
  listings:"M8 6h12 M8 12h12 M8 18h12 M4 6h.01 M4 12h.01 M4 18h.01",
  details:"M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6",
  preprocess:"M3 5h18l-7 8v5l-4 2v-7z",
  validation:"M12 22s8-4 8-11V6l-8-3-8 3v5c0 7 8 11 8 11z M8.5 12l2.5 2.5 4.5-5",
  publish:"M3 4h18v13H3z M8 21h8 M12 17v4 M7 13V9 M12 13V7 M17 13v-3",
};
const fmt = (n:number|null|undefined) => n == null ? "—" : n.toLocaleString("vi-VN",{maximumFractionDigits:2});
const date = (s:string) => new Date(s).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh",dateStyle:"short",timeStyle:"short"});
const label = (name:string) => status[name] ?? flow.find(step=>step.id===name)?.title ?? name;
const query = (values:Record<string,string>) => new URLSearchParams(Object.entries(values).filter(([,value])=>value)).toString();

async function api<T>(path:string, options?:RequestInit):Promise<T>{
  const response = await fetch("/api"+path,options);
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail==="string" ? body.detail : "Yêu cầu không hợp lệ.");
  return body as T;
}

function Chart({title,points,horizontal=false,unit="",kind="bar",onPick}:{title:string;points:Point[];horizontal?:boolean;unit?:string;kind?:"bar"|"line"|"donut";onPick?:(name:string)=>void}){
  const node = useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const element=node.current;
    if (!element) return;
    const chart=init(element);
    const categories={type:"category",data:points.map(point=>point.name),axisTick:{show:false},axisLine:{lineStyle:{color:"#dce4f0"}},axisLabel:{color:"#536177",hideOverlap:true}};
    const values={type:"value",axisLabel:{color:"#536177",formatter:(value:number)=>fmt(value)},splitLine:{lineStyle:{color:"#edf0f6"}}};
    const option={
      animation:!matchMedia("(prefers-reduced-motion: reduce)").matches,
      grid:{left:8,right:22,bottom:8,top:18,containLabel:true},
      color:["#3975ef","#49aeab","#94a3b8"],
      tooltip:{trigger:kind==="donut"?"item":"axis",valueFormatter:(value:number)=>fmt(value)+unit},
      xAxis:horizontal?values:categories,yAxis:horizontal?{...categories,inverse:true}:values,
    };
    if(kind==="donut"){
      const {xAxis,yAxis,...pieOption}=option;
      chart.setOption({...pieOption,series:[{type:"pie",radius:["59%","81%"],avoidLabelOverlap:true,
        label:{show:false},itemStyle:{borderColor:"#fff",borderWidth:3,borderRadius:6},data:points}]});
    }else{
      chart.setOption({...option,series:kind==="line"?[{type:"line",smooth:.3,symbolSize:6,
        areaStyle:{color:"rgba(57,117,239,.09)"},data:points.map(point=>point.value)}]:
        [{type:"bar",barMaxWidth:46,data:points.map(point=>({value:point.value,
          itemStyle:{color:point.value<0?"#ce634a":horizontal?"#3975ef":"#4d78e0",borderRadius:horizontal?[0,4,4,0]:[5,5,0,0]}}))}]});
    }
    if(onPick)chart.on("click","series",event=>onPick(event.name));
    const observer=new ResizeObserver(()=>chart.resize());
    observer.observe(element);
    return ()=>{observer.disconnect();chart.dispose();};
  },[points,horizontal,unit,kind,onPick]);
  return <section className={"panel report-chart"+(kind==="donut"?" report-donut":"")}><h2>{title}</h2>{points.length ? <><div className="chart" ref={node} role="img" aria-label={title+" — "+points.map(point=>point.name+" "+fmt(point.value)).join(", ")}/>
    {kind==="donut"&&<ul className="chart-key">{points.map(point=><li key={point.name}><span>{point.name}</span><strong>{fmt(point.value)}</strong></li>)}</ul>}</> : <p>Không có dữ liệu phù hợp.</p>}</section>;
}

function MarketReport({market,onFilter}:{market:Market;onFilter:(key:string,name:string)=>void}){
  const {metrics,charts}=market;
  const cards=[
    ["Tổng tin",fmt(metrics.total),fmt(metrics.verified)+" tin đã xác minh"],
    ["Xe cũ đang rao",fmt(metrics.used),fmt(metrics.brands)+" hãng · "+fmt(metrics.models)+" dòng xe"],
    ["Giá rao trung vị",fmt(metrics.median), "Triệu đồng"],
    ["Tỷ lệ đã bán",metrics.verified?fmt(100*(metrics.sold??0)/metrics.verified)+"%":"—",fmt(metrics.sold)+" tin đã bán"],
    ["Tổng giá trị xe đã bán",metrics.sold_value_vnd==null?"—":fmt(metrics.sold_value_vnd/1e9)+" tỷ ₫","Cộng theo giá rao"],
  ];
  return <>
    <dl className="report-metrics">{cards.map(([name,value,detail])=><div key={name}><dt>{name}</dt><dd>{value}</dd><span>{detail}</span></div>)}</dl>
    <div className="report-lead">
      <Chart title="Phân bố giá rao (triệu đồng)" points={charts.price} unit=" tin"/>
      <Chart title="Cơ cấu xe đang rao và đã bán" points={charts.condition} kind="donut" unit=" tin" onPick={name=>onFilter("condition",name)}/>
    </div>
    <section className="report-group"><h2>Nguồn cung</h2><div className="charts">
      <Chart title="Hãng có nhiều tin nhất" points={charts.brand} horizontal unit=" tin" onPick={name=>onFilter("brand",name)}/>
      <Chart title="Tỉnh thành có nhiều tin nhất" points={charts.province} horizontal unit=" tin" onPick={name=>onFilter("province",name)}/>
      <Chart title="Số tin theo năm sản xuất" points={charts.year} kind="line" unit=" tin" onPick={name=>onFilter("year",name)}/>
      <Chart title="Phân bố số km đã đi" points={charts.mileage} unit=" tin"/>
      <Chart title="Số tin theo kiểu thân xe" points={charts.body_type} horizontal unit=" tin" onPick={name=>onFilter("body_type",name)}/>
      <Chart title="Trạng thái tin rao" points={charts.status.map(point=>({...point,name:label(point.name)}))} kind="donut" unit=" tin"/>
    </div></section>
    <section className="report-group"><h2>Mặt bằng giá</h2><div className="charts">
      <Chart title="Giá trung vị theo hãng" points={charts.brand_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("brand",name)}/>
      <Chart title="Giá trung vị theo tỉnh thành" points={charts.province_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("province",name)}/>
      <Chart title="Giá trung vị theo kiểu thân xe" points={charts.body_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("body_type",name)}/>
      <Chart title="Mức độ đầy đủ của dữ liệu" points={charts.quality} horizontal unit=" tin"/>
    </div></section>
  </>;
}

function Listings({rows,onPick}:{rows:Row[];onPick?:(row:Row)=>void}){
  return <div className="scroll"><table><thead><tr><th>Mã tin</th><th>Xe</th><th>Năm</th><th>Số km</th><th>Tỉnh thành</th><th>Giá (triệu ₫)</th><th>Trạng thái</th></tr></thead>
  <tbody>{rows.map(row=><tr key={row.listing_id} className={onPick?"clickable-row":undefined} onClick={onPick?()=>onPick(row):undefined}>
    <td>{onPick?<button className="link" type="button" aria-label={"Xem chi tiết tin "+row.listing_id}>{row.listing_id}</button>:row.listing_id}</td>
    <td><strong>{row.brand} {row.model}</strong>{row.trim&&<small className="trim-label">{row.trim}</small>}</td><td>{fmt(row.year)}</td><td>{fmt(row.mileage_km)}</td><td>{row.province}</td><td>{fmt(row.price_vnd==null?null:row.price_vnd/1e6)}</td><td><span className={"listing-status "+row.listing_status}>{label(row.listing_status)}</span></td>
  </tr>)}</tbody></table>{!rows.length&&<p>Không có tin phù hợp.</p>}</div>;
}

function ListingDetail({row,features,onClose}:{row:Row;features:Record<string,string>;onClose:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{dialog.current?.showModal();},[]);
  return <dialog className="listing-detail" ref={dialog} onClose={onClose} aria-labelledby="listing-title">
    <div className="detail-heading"><div><p>Tin {row.listing_id}</p><h2 id="listing-title">{row.brand} {row.model} {row.trim}</h2></div><form method="dialog"><button className="secondary">Đóng</button></form></div>
    <dl className="details">{Object.entries(row).map(([key,value])=><div key={key}><dt>{features[key]??names[key]??({listing_id:"Mã tin",price_vnd:"Giá rao (₫)"}[key])??key}</dt><dd>{typeof value==="number"?fmt(value):value?label(value):"—"}</dd></div>)}</dl>
  </dialog>;
}

function Comparable({result}:{result:Comparison}){
  return <section className="panel"><h2>{fmt(result.count)} tin tương đồng</h2>
    {result.median!=null?<><div className="kpis">{[["Q1",result.q1],["Trung vị",result.median],["Q3",result.q3]].map(([key,value])=><div key={key}><small>{key}</small><strong>{fmt(Number(value))} triệu ₫</strong></div>)}</div>
      {result.position&&<p>{result.position} · Chênh lệch với trung vị {fmt(result.difference)} triệu ₫</p>}</>:<p>{result.reason??"Cần ít nhất 10 tin tương đồng để đề xuất khoảng giá."}</p>}
    {result.rows?.length?<Listings rows={result.rows}/>:null}
  </section>;
}

function PipelineFlow({job, signedIn, onStop, busy=false}:{job?:Job;signedIn:boolean;onStop?:()=>void;busy?:boolean}){
  const stage=job?.stage==="finished"?"publish":job?.stage;
  const importing=job?.kind==="import";
  const source:FlowStep={id:"source",title:importing?"Tệp CSV":"Bonbanh.com",
    description:importing?"Dữ liệu từ tệp đã tải lên.":"Nguồn tin rao xe."};
  const steps=[source, ...(importing?flow.slice(3):flow)];
  const index=steps.findIndex(step=>step.id===stage);
  const activeTitle=steps[index]?.title;
  const stopping=job?.detail.cancel_requested===true;
  return <section className="panel pipeline-flow" aria-labelledby="flow-title">
    <div className="flow-heading">
      <div><h2 id="flow-title">Luồng thu thập dữ liệu</h2>
        <p>{job ? (job.kind==="import"?"Nhập CSV":"Thu thập Bonbanh")+" · "+(job.mode==="full"?"Toàn bộ dữ liệu":"Bổ sung dữ liệu")
          : signedIn?"Chưa có đợt cập nhật dữ liệu.":"Đăng nhập để xem tiến độ của đợt cập nhật."}</p>
      </div>
      {job&&<div className="flow-summary"><strong aria-live="polite">{stopping?"Đang dừng":label(job.state)}{job.state==="running"&&activeTitle?" · "+activeTitle:""}</strong><span>{fmt(job.seconds)} giây</span>
        {onStop&&<button className="stop-collection" disabled={busy||stopping} onClick={onStop}>
          {stopping?"Đang dừng…":"Dừng thu thập"}
        </button>}
      </div>}
    </div>
    <ol className={"flow-steps"+(importing?" flow-import":"")} aria-label="Các bước xử lý">
      {steps.map((step,position)=>{
        const state=!job?"idle":job.state==="done"||position<index?"done"
          : position===index&&job.state==="failed"?"failed"
          : position===index&&(job.state==="cancelled"||stopping)?"stopped"
          : position===index&&job.state==="running"?"running":"waiting";
        const progress=job&&step.counter?job.detail[step.counter] as Progress|undefined:undefined;
        const stateText={idle:"",done:"Hoàn tất",failed:"Gặp lỗi",running:"Đang thực hiện",waiting:"Đang chờ",stopped:stopping?"Đang dừng":"Đã dừng"}[state];
        const next=position+1;
        const connection=job?.state==="done"||next<index?"passed":next===index&&job?.state==="running"&&!stopping?"energized"
          : next===index&&job?.state==="failed"?"interrupted":"";
        return <li key={step.id} className={"flow-step "+state} aria-current={state==="running"?"step":undefined}>
          <span className="flow-marker" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
              <path d={flowIcons[step.id]}/>
            </svg>
            {(state==="done"||state==="failed")&&<span className="flow-result-icon">{state==="done"?"✓":"!"}</span>}
            {state==="running"&&<span className="flow-orbit" data-motion-decorative/>}
          </span>
          {next<steps.length&&<span className={"flow-connector "+connection} aria-hidden="true">
            {connection==="energized"&&<span className="flow-signal" data-motion-decorative/>}
          </span>}
          <div><h3>{step.title}</h3><p>{step.description}</p>
          {stateText&&<span className="flow-status">{stateText}</span>}
          {progress&&<div className="flow-counter">
            <progress aria-label={step.title} value={progress.done} max={progress.total||1}/>
            <span>{fmt(progress.done)} / {fmt(progress.total)} {step.unit} · {fmt(progress.success)} {step.success}</span>
          </div>}
          </div>
        </li>;
      })}
    </ol>
    {job?.state==="failed"&&typeof job.detail.error==="string"&&<p className="notice error" role="alert">{job.detail.error}</p>}
    {job?.state==="cancelled"&&<p className="notice">Đã dừng thu thập. Chọn Tiếp tục trong lịch sử để chạy tiếp từ checkpoint.</p>}
    {job?.state==="done"&&<div className="flow-results" aria-label="Kết quả cập nhật">
      {Object.entries({added:"Tin mới",changed:"Tin thay đổi",duplicates:"Tin trùng",validated:"Tin đã kiểm tra"}).map(([field,title])=>
        typeof job.detail[field]==="number"&&<span key={field}><strong>{fmt(job.detail[field] as number)}</strong> {title.toLowerCase()}</span>)}
    </div>}
  </section>;
}

function App(){
  const readView=()=>location.pathname==="/market"?"dashboard":location.pathname.slice(1)||"dashboard";
  const [view,setView]=useState(readView);
  const [filters,setFilters]=useState<Record<string,string>>({});
  const [vehicle,setVehicle]=useState<Record<string,string>>({});
  const [features,setFeatures]=useState<Record<string,string>>({});
  const [asking,setAsking]=useState("");
  const [market,setMarket]=useState<Market>();
  const [vehicleOptions,setVehicleOptions]=useState<Market["options"]>({});
  const [result,setResult]=useState<Comparison>();
  const [pred,setPred]=useState<Prediction>();
  const [list,setList]=useState<Page>();
  const [search,setSearch]=useState("");
  const [sort,setSort]=useState("listing_id");
  const [page,setPage]=useState(1);
  const [revision,setRevision]=useState(0);
  const [refresh,setRefresh]=useState(0);
  const [jobs,setJobs]=useState<Job[]>([]);
  const [models,setModels]=useState<Registry>();
  const [secret,setSecret]=useState("");
  const [key,setKey]=useState("");
  const [mode,setMode]=useState("incremental");
  const [file,setFile]=useState<File>();
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [selected,setSelected]=useState<Row>();
  const [sample,setSample]=useState<Row>();
  const [note,setNote]=useState("");
  const fail=(problem:unknown)=>setError(problem instanceof Error?problem.message:String(problem));
  const go=(next:string)=>{history.pushState(null,"","/"+next);setView(next);setError("");setNote("");};
  useEffect(()=>{
    const pop=()=>setView(readView());
    if(location.pathname==="/market")history.replaceState(null,"","/dashboard");
    window.addEventListener("popstate",pop);
    const events=new EventSource("/api/events");
    events.onmessage=()=>setRevision(value=>value+1);
    api<Record<string,string>>("/features").then(setFeatures).catch(fail);
    return ()=>{events.close();window.removeEventListener("popstate",pop);};
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    api<Market>("/market?"+query(filters),{signal:controller.signal}).then(setMarket)
      .catch(problem=>{if(problem.name!=="AbortError")fail(problem);});
    return ()=>controller.abort();
  },[filters,revision]);
  useEffect(()=>{
    if(view!=="compare"&&view!=="predict")return;
    const controller=new AbortController();
    api<Market>("/market?"+query(vehicle),{signal:controller.signal}).then(data=>setVehicleOptions(data.options))
      .catch(problem=>{if(problem.name!=="AbortError")fail(problem);});
    return ()=>controller.abort();
  },[vehicle,view,revision]);
  useEffect(()=>{
    if(view!=="listings")return;
    const controller=new AbortController();
    const timer=setTimeout(()=>api<Page>("/listings?"+query({...filters,search,sort,page:String(page)}),{signal:controller.signal})
      .then(setList).catch(problem=>{if(problem.name!=="AbortError")fail(problem);}),180);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[view,filters,search,sort,page,revision]);
  useEffect(()=>{
    if(view==="models")api<Registry>("/models").then(setModels).catch(fail);
    if(!key||(view!=="pipeline"&&view!=="models"))return;
    let stopped=false;
    const load=()=>api<Job[]>("/admin/jobs",{headers:{Authorization:"Bearer "+key}})
      .then(rows=>{if(!stopped)setJobs(rows);}).catch(problem=>{if(!stopped)fail(problem);});
    load();
    const timer=setInterval(()=>{load();if(view==="models")api<Registry>("/models").then(setModels).catch(fail);},2500);
    return ()=>{stopped=true;clearInterval(timer);};
  },[view,key,refresh,revision]);
  const submit=async(event:FormEvent)=>{
    event.preventDefault();setError("");setBusy(true);
    const payload={method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({values:vehicle,asking:asking?Number(asking):null})};
    try{
      if(view==="predict")setPred(await api<Prediction>("/predict",payload));
      else setResult(await api<Comparison>("/compare",payload));
    }catch(problem){fail(problem);}finally{setBusy(false);}
  };
  const demo=async()=>{
    setBusy(true);setError("");setPred(undefined);setSample(undefined);
    try{
      const row=await api<Row>("/listings/sample");
      const values=Object.fromEntries(Object.keys(features).map(name=>[name,String(row[name]??"")]));
      setVehicle(values);setSample(row);
      setPred(await api<Prediction>("/predict",{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({values})
      }));
    }catch(problem){fail(problem);}finally{setBusy(false);}
  };
  const manage=async(path:string,body?:File)=>{
    setBusy(true);setError("");setNote("");
    try{
      await api(path,{method:"POST",body,headers:{Authorization:"Bearer "+key}});
      setNote("Đã nhận yêu cầu.");setRefresh(value=>value+1);
    }catch(problem){fail(problem);}finally{setBusy(false);}
  };
  const updateField=(name:string,value:string,isVehicle:boolean)=>{
    const change=(current:Record<string,string>)=>{
      const next={...current,[name]:value};
      if(name==="brand"){delete next.model;delete next.trim;}
      if(name==="model")delete next.trim;
      return next;
    };
    if(isVehicle){setVehicle(change);setResult(undefined);setPred(undefined);setSample(undefined);}
    else{setPage(1);setFilters(change);}
  };
  const active=jobs.some(job=>job.state==="queued"||job.state==="running");
  const latestDataJob=jobs.find(job=>job.kind!=="train"&&(job.state==="queued"||job.state==="running"))
    ?? jobs.find(job=>job.kind!=="train");
  const collecting=jobs.find(job=>job.kind==="crawl"&&(job.state==="queued"||job.state==="running"));
  const title=nav.find(([path])=>path===view)?.[1]??"Tổng quan";
  return <div className="shell"><aside className="sidebar"><a className="identity" href="/dashboard"><span className="mark" aria-hidden="true">B</span><span>Bonbanh<span className="identity-sub">Analytics · DS111</span></span></a>
    <nav aria-label="Điều hướng">{nav.map(([path,name])=><a href={"/"+path} key={path} aria-current={view===path?"page":undefined} onClick={event=>{event.preventDefault();go(path);}}>{name}</a>)}</nav>
    <a className="source" href="https://bonbanh.com/oto" target="_blank" rel="noreferrer">Nguồn dữ liệu · Bonbanh.com ↗</a>
  </aside><main><header><h1>{title}</h1>
  {market&&<div className="metadata"><span>Cập nhật dữ liệu lần cuối</span><time dateTime={market.meta.updated}>{/^\d{4}-\d{2}-\d{2}$/.test(market.meta.updated)?market.meta.updated.split("-").reverse().join("/"):date(market.meta.updated)}</time></div>}</header>
  {error&&<p role="alert" className="notice error">{error}</p>}{note&&<p role="status" className="notice">{note}</p>}
  {(view==="dashboard"||view==="listings")&&market&&<details className="panel report-filters" open><summary>Bộ lọc</summary><div className="filters">{Object.entries(market.options).map(([key,options])=><label key={key}>{names[key]}<select value={filters[key]??""} onChange={event=>updateField(key,event.target.value,false)}><option value="">Tất cả</option>{Array.from(new Set([...(filters[key]?[filters[key]]:[]),...options])).map(value=><option key={value} value={value}>{label(value)}</option>)}</select></label>)}<button className="secondary" onClick={()=>{setFilters({});setPage(1);}}>Bỏ lọc</button></div></details>}
  {view==="dashboard"&&market&&<MarketReport market={market} onFilter={(key,name)=>updateField(key,filters[key]===name?"":name,false)}/>}
  {(view==="compare"||view==="predict")&&<><form className="panel" onSubmit={submit}><div className="report-action"><h2>Thông số xe</h2>{view==="predict"&&<button type="button" className="secondary" disabled={busy||!Object.keys(features).length} onClick={demo}>Lấy mẫu ngẫu nhiên</button>}</div>
  {view==="predict"&&sample&&<p className="demo-source">Mẫu từ tin {sample.listing_id} · Giá rao {fmt(sample.price_vnd/1e6)} triệu ₫</p>}
  <fieldset className="filters" disabled={busy}>{(view==="compare"?["brand","model","trim","year","mileage_km"]:Object.keys(features)).map(name=><label key={name}>{features[name]??names[name]??name}<input value={vehicle[name]??""} list={vehicleOptions[name]?"choices-"+name:undefined} type={["year","mileage_km","seats","doors","engine_l"].includes(name)?"number":"text"} min="0" step={name==="engine_l"?"0.01":undefined} onChange={event=>updateField(name,event.target.value,true)}/>{vehicleOptions[name]&&<datalist id={"choices-"+name}>{vehicleOptions[name].map(value=><option key={value} value={value}/>)}</datalist>}</label>)}
  {view==="compare"&&<label>Giá dự kiến (triệu ₫)<input type="number" min="0" value={asking} onChange={event=>{setAsking(event.target.value);setResult(undefined);}}/></label>}
  <button disabled={busy}>{busy?"Đang xử lý…":view==="compare"?"So sánh giá":"Dự đoán giá"}</button></fieldset></form>
  {view==="compare"&&result&&<Comparable result={result}/>}
  {view==="predict"&&pred&&<><div className="kpis"><div><small>Giá rao dự đoán</small><strong>{fmt(pred.price)} triệu ₫</strong></div><div><small>Giá cơ sở SHAP</small><strong>{fmt(pred.base)} triệu ₫</strong></div><div><small>Phiên bản model</small><strong>{pred.version.slice(0,12)}</strong></div></div><Chart title="Đóng góp của biến vào giá dự đoán" points={pred.shap.slice(0,10).map(([name,value])=>({name:features[name]??name,value}))} horizontal unit=" triệu ₫"/><Comparable result={pred.market}/></>}</>}
  {view==="listings"&&<section className="panel"><div className="toolbar"><label>Tìm tin<input type="search" value={search} onChange={event=>{setSearch(event.target.value);setPage(1);}}/></label><label>Sắp xếp<select value={sort} onChange={event=>{setSort(event.target.value);setPage(1);}}><option value="listing_id">Mã tin</option><option value="price_vnd">Giá giảm dần</option><option value="year">Năm mới nhất</option><option value="mileage_km">Số km giảm dần</option></select></label></div>
  {list&&<><Listings rows={list.rows} onPick={row=>api<Row>("/listings/"+row.listing_id).then(setSelected).catch(fail)}/><div className="toolbar table-pages"><button className="secondary" disabled={page<=1} onClick={()=>setPage(page-1)}>Trang trước</button><span>Trang {page} · {fmt(list.total)} tin</span><button className="secondary" disabled={page*25>=list.total} onClick={()=>setPage(page+1)}>Trang sau</button></div></>}</section>}
  {view==="listings"&&selected&&<ListingDetail row={selected} features={features} onClose={()=>setSelected(undefined)}/>}
  {view==="pipeline"&&<PipelineFlow job={latestDataJob} signedIn={Boolean(key)} busy={busy}
    onStop={key&&collecting?()=>manage("/admin/jobs/"+collecting.id+"/stop"):undefined}/>}
  {(view==="pipeline"||view==="models")&&!key&&<form className="panel toolbar" onSubmit={async event=>{event.preventDefault();setError("");try{setJobs(await api<Job[]>("/admin/jobs",{headers:{Authorization:"Bearer "+secret}}));setKey(secret);setSecret("");}catch(problem){fail(problem);}}}><label>Mật khẩu quản trị<input required type="password" value={secret} onChange={event=>setSecret(event.target.value)}/></label><button>Đăng nhập</button></form>}
  {(view==="pipeline"||view==="models")&&key&&<div className="toolbar"><button className="secondary" onClick={()=>{setKey("");setJobs([]);}}>Đăng xuất</button></div>}
  {view==="pipeline"&&key&&<><section className="panel"><h2>Cập nhật dữ liệu</h2><div className="toolbar"><label>Chế độ<select value={mode} onChange={event=>setMode(event.target.value)}><option value="incremental">Bổ sung hoặc sửa tin</option><option value="full">Thay toàn bộ dữ liệu</option></select></label><button disabled={busy||active} onClick={()=>manage("/admin/jobs/crawl?mode="+mode)}>Thu thập Bonbanh</button><label>Tệp CSV<input type="file" accept=".csv,text/csv" onChange={event=>setFile(event.target.files?.[0])}/></label><button disabled={!file||busy||active} onClick={()=>manage("/admin/import?mode="+mode,file)}>Nhập dữ liệu</button></div></section>
  <section className="panel"><h2>Lịch sử tác vụ</h2>{!jobs.length&&<p>Chưa có tác vụ.</p>}{jobs.map(job=><article className="run" key={job.id}><div className="toolbar"><strong>{label(job.kind)}</strong><span>{label(job.state)} · {label(job.stage)} · {fmt(job.seconds)} giây</span><span>{date(job.created)}</span>{job.state!=="done"&&<button disabled={busy} onClick={()=>manage("/admin/resume/"+job.id)}>Tiếp tục</button>}</div>
  {["pages","details"].map(name=>{const progress=job.detail[name] as {done:number;total:number;success:number}|undefined;return progress&&<label key={name}>{name==="pages"?"Trang đã thu thập":"Chi tiết đã kiểm tra"} {progress.done}/{progress.total} · {progress.success} {name==="pages"?"tin duy nhất":"tin đủ thông tin"}<progress value={progress.done} max={progress.total||1}/></label>;})}
  <div className="toolbar">{Object.entries({validated:"Tin đã kiểm tra",added:"Tin mới",changed:"Tin thay đổi",duplicates:"Tin trùng",incomplete:"Chi tiết chưa đầy đủ"}).map(([name,text])=>typeof job.detail[name]==="number"&&<span key={name}>{text} {fmt(job.detail[name] as number)}</span>)}</div>{typeof job.detail.error==="string"&&<p role="alert">{job.detail.error}</p>}</article>)}</section></>}
  {view==="models"&&models&&<section className="panel"><div className="toolbar"><h2>Phiên bản model</h2>{key&&<button disabled={busy||active} onClick={()=>manage("/admin/jobs/train")}>Huấn luyện model mới</button>}</div>{key&&jobs.find(job=>job.kind==="train")&&<p>Tác vụ gần nhất · {label(jobs.find(job=>job.kind==="train")!.state)} · {label(jobs.find(job=>job.kind==="train")!.stage)}</p>}<div className="scroll"><table><thead><tr><th>Phiên bản</th><th>MAE (triệu ₫)</th><th>RMSE (triệu ₫)</th><th>R²</th><th>Trạng thái</th></tr></thead><tbody>{models.models.map(model=><tr key={model.version}><td>{model.version}</td><td>{fmt(model.metrics.mae)}</td><td>{fmt(model.metrics.rmse)}</td><td>{fmt(model.metrics.r2)}</td><td>{model.version===models.active?"Đang dùng":key?<button disabled={busy} onClick={()=>manage("/admin/models/"+model.version+"/activate")}>Kích hoạt</button>:"Sẵn sàng"}</td></tr>)}</tbody></table></div></section>}
  {!market&&!error&&<p role="status">Đang tải dữ liệu thị trường…</p>}
  </main></div>;
}
createRoot(document.getElementById("root")!).render(<App/>);
