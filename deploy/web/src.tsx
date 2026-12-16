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

const nav = [["dashboard","Tổng quan"],["compare","Định giá tham khảo"],["predict","Dự đoán giá xe"],["listings","Bộ dữ liệu"],["pipeline","Data Pipeline"],["models","Quản lý model"]];
const names:Record<string,string> = {brand:"Hãng xe",model:"Dòng xe",trim:"Phiên bản",province:"Tỉnh thành",year:"Năm sản xuất",condition:"Tình trạng xe",listing_status:"Trạng thái tin",body_type:"Kiểu thân xe",price:"Khoảng giá (triệu ₫)",mileage:"Số km đã đi",quality:"Mức độ đầy đủ của dữ liệu"};
const status:Record<string,string> = {listed:"Đang rao",sold:"Đã bán",unverified:"Chưa xác minh",waiting:"Đang chờ",listings:"Thu thập danh sách",details:"Thu thập chi tiết",preprocess:"Tiền xử lý",validation:"Kiểm tra dữ liệu",finished:"Hoàn tất",training:"Huấn luyện",evaluation:"Đánh giá",queued:"Đang chờ",running:"Đang chạy",done:"Hoàn tất",failed:"Thất bại",crawl:"Thu thập",import:"Nhập CSV",train:"Huấn luyện"};
const collectionMode:Record<string,string>={continuous:"Bổ sung tin mới",incremental:"Bổ sung nhanh",backfill:"Quét bù tin còn thiếu",full:"Thu thập toàn bộ"};
status.cancelled = "Đã dừng";
type Progress = {done:number;total:number;success:number};
type FlowStep = {id:string;title:string;counter?:string;unit?:string};
const flow:FlowStep[] = [
  {id:"listings", title:"Thu thập danh sách", counter:"pages", unit:"trang"},
  {id:"details", title:"Thu thập chi tiết", counter:"details", unit:"tin"},
  {id:"preprocess", title:"Tiền xử lý"},
  {id:"validation", title:"Kiểm tra dữ liệu"},
  {id:"publish", title:"Cập nhật dashboard"},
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
const recordedDate = (value:string|number|null) => typeof value==="string"
  ? new Date(value).toLocaleDateString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh",day:"2-digit",month:"2-digit",year:"numeric"}) : "—";
const label = (name:string) => status[name] ?? flow.find(step=>step.id===name)?.title ?? name;
const query = (values:Record<string,string>) => new URLSearchParams(Object.entries(values).filter(([,value])=>value)).toString();

async function api<T>(path:string, options?:RequestInit):Promise<T>{
  const response = await fetch("/api"+path,options);
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail==="string" ? body.detail : "Yêu cầu không hợp lệ.");
  return body as T;
}

function Chart({title,points,horizontal=false,unit="",kind="bar",onPick,className="",subtitle,highlight,dates=false,tone="#3975ef"}:{
  title:string;points:Point[];horizontal?:boolean;unit?:string;kind?:"bar"|"line"|"donut";
  onPick?:(name:string)=>void;className?:string;subtitle?:string;highlight?:string;dates?:boolean;tone?:string;
}){
  const node = useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const element=node.current;
    if (!element) return;
    const chart=init(element);
    const categories={type:"category",boundaryGap:kind!=="line",data:points.map(point=>point.name),
      axisTick:{show:false},axisLine:{lineStyle:{color:"#dce4f0"}},
      axisLabel:{color:"#536177",hideOverlap:true,fontSize:horizontal?10:11,
        interval:horizontal||points.length<=6?0:"auto",width:horizontal?106:undefined,
        overflow:horizontal?"truncate":undefined,
        formatter:dates?(value:string)=>value.slice(5).split("-").reverse().join("/"):undefined}};
    const values={type:"value",splitNumber:horizontal?3:4,
      axisLabel:{color:"#536177",hideOverlap:true,fontSize:11,formatter:(value:number)=>fmt(value)},
      splitLine:{lineStyle:{color:"#edf0f6"}}};
    const option={
      animation:!matchMedia("(prefers-reduced-motion: reduce)").matches,
      grid:{left:8,right:22,bottom:8,top:18,containLabel:true},
      color:kind==="donut"?["#3975ef","#159c8b","#d68b24"]:[tone],
      tooltip:{trigger:kind==="donut"?"item":"axis",valueFormatter:(value:number)=>fmt(value)+unit},
      xAxis:horizontal?values:categories,yAxis:horizontal?{...categories,inverse:true}:values,
    };
    if(kind==="donut"){
      const {xAxis,yAxis,...pieOption}=option;
      chart.setOption({...pieOption,series:[{type:"pie",radius:["59%","81%"],avoidLabelOverlap:true,
        label:{show:false},itemStyle:{borderColor:"#fff",borderWidth:3,borderRadius:6},data:points}]});
    }else{
      chart.setOption({...option,series:kind==="line"?[{type:"line",smooth:.25,symbolSize:6,showSymbol:!dates,
        lineStyle:{width:3,color:tone},
        areaStyle:{color:{type:"linear",x:0,y:0,x2:0,y2:1,colorStops:[
          {offset:0,color:tone+"4d"},{offset:1,color:tone+"05"}]}},data:points.map(point=>point.value)}]:
        [{type:"bar",barMaxWidth:46,data:points.map(point=>({value:point.value,
          itemStyle:{color:point.value<0?"#ce634a":tone,borderRadius:horizontal?[0,4,4,0]:[5,5,0,0]}}))}]});
    }
    if(onPick)chart.on("click","series",event=>onPick(event.name));
    const observer=new ResizeObserver(()=>chart.resize());
    observer.observe(element);
    return ()=>{observer.disconnect();chart.dispose();};
  },[points,horizontal,unit,kind,onPick,dates,tone]);
  return <section className={["panel","report-chart",kind==="donut"?"report-donut":"",className].filter(Boolean).join(" ")}>
    <div className="chart-heading"><div><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div>{highlight&&<strong>{highlight}</strong>}</div>
    {points.length ? <><div className="chart" ref={node} role="img" aria-label={title+" — "+points.map(point=>point.name+" "+fmt(point.value)).join(", ")}/>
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
  const trend=charts.posting_trend??[];
  const period=trend.length?recordedDate(trend[0].name)+" – "+recordedDate(trend[trend.length-1].name):undefined;
  const statusPoints=charts.status.map(point=>({...point,name:label(point.name)}));
  return <div className="market-report">
    <dl className="report-metrics">{cards.map(([name,value,detail])=><div key={name}>
      <dt>{name}</dt><dd>{value}</dd><span>{detail}</span>
    </div>)}</dl>
    <div className="market-grid">
      <Chart className="market-trend" title="Xu hướng tin đăng" points={trend} kind="line" dates
        subtitle={period} highlight={trend.length?fmt(trend.reduce((total,point)=>total+point.value,0))+" tin":undefined} unit=" tin"/>
      <Chart className="market-status" title="Trạng thái tin rao" points={statusPoints} kind="donut" unit=" tin"
        onPick={name=>{const match=charts.status.find(point=>label(point.name)===name);if(match)onFilter("listing_status",match.name);}}/>
      <Chart title="Hãng có nhiều tin nhất" points={charts.brand.slice(0,8)} horizontal unit=" tin"
        onPick={name=>onFilter("brand",name)}/>
      <Chart title="Phân bố giá rao" subtitle="Triệu đồng" points={charts.price} tone="#159c8b" unit=" tin"/>
      <Chart title="Tỉnh thành có nhiều tin nhất" points={charts.province.slice(0,8)} horizontal tone="#5b62d9" unit=" tin"
        onPick={name=>onFilter("province",name)}/>
    </div>
    <section className="market-grid market-extra" aria-label="Các biểu đồ thị trường khác">
        <Chart title="Tình trạng xe" points={charts.condition} kind="donut" unit=" tin" onPick={name=>onFilter("condition",name)}/>
        <Chart title="Số tin theo năm sản xuất" points={charts.year} kind="line" unit=" tin" onPick={name=>onFilter("year",name)}/>
        <Chart title="Phân bố số km đã đi" points={charts.mileage} tone="#159c8b" unit=" tin"/>
        <Chart title="Số tin theo kiểu thân xe" points={charts.body_type} horizontal unit=" tin" onPick={name=>onFilter("body_type",name)}/>
        <Chart title="Giá trung vị theo hãng" points={charts.brand_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("brand",name)}/>
        <Chart title="Giá trung vị theo tỉnh thành" points={charts.province_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("province",name)}/>
        <Chart title="Giá trung vị theo kiểu thân xe" points={charts.body_price} horizontal unit=" triệu ₫" onPick={name=>onFilter("body_type",name)}/>
        <Chart title="Mức độ đầy đủ của dữ liệu" points={charts.quality} horizontal tone="#159c8b" unit=" tin"/>
    </section>
  </div>;
}

function Listings({rows,onPick}:{rows:Row[];onPick?:(row:Row)=>void}){
  return <div className="scroll"><table><thead><tr><th>Mã tin</th>{onPick&&<><th>Ngày đăng</th><th>Ngày ghi nhận</th></>}<th>Xe</th><th>Năm</th><th>Số km</th><th>Tỉnh thành</th><th>Giá (triệu ₫)</th><th>Trạng thái</th></tr></thead>
  <tbody>{rows.map(row=><tr key={row.listing_id} className={onPick?"clickable-row":undefined} onClick={onPick?()=>onPick(row):undefined}>
    <td>{onPick?<button className="link" type="button" aria-label={"Xem chi tiết tin "+row.listing_id}>{row.listing_id}</button>:row.listing_id}</td>
    {onPick&&<><td>{recordedDate(row.posted_date)}</td><td>{recordedDate(row.recorded_at)}</td></>}
    <td><strong>{row.brand} {row.model}</strong>{row.trim&&<small className="trim-label">{row.trim}</small>}</td><td>{fmt(row.year)}</td><td>{fmt(row.mileage_km)}</td><td>{row.province}</td><td>{fmt(row.price_vnd==null?null:row.price_vnd/1e6)}</td><td><span className={"listing-status "+row.listing_status}>{label(row.listing_status)}</span></td>
  </tr>)}</tbody></table>{!rows.length&&<p>Không có tin phù hợp.</p>}</div>;
}

function ListingDetail({row,features,onClose}:{row:Row;features:Record<string,string>;onClose:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{dialog.current?.showModal();},[]);
  return <dialog className="listing-detail" ref={dialog} onClose={onClose} aria-labelledby="listing-title">
    <div className="detail-heading"><div><p>Tin {row.listing_id}</p><h2 id="listing-title">{row.brand} {row.model} {row.trim}</h2></div><form method="dialog"><button className="secondary">Đóng</button></form></div>
    <dl className="details">{Object.entries(row).map(([key,value])=><div key={key}><dt>{features[key]??names[key]??({listing_id:"Mã tin",price_vnd:"Giá rao (₫)",posted_date:"Ngày đăng",recorded_at:"Ngày ghi nhận"}[key])??key}</dt><dd>{key==="recorded_at"||key==="posted_date"?recordedDate(value):typeof value==="number"?fmt(value):value?label(value):"—"}</dd></div>)}</dl>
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
  const noNewListings=job?.state==="done"&&job.detail.new_candidates===0;
  const stage=job?.stage==="finished"?(noNewListings?"listings":"publish"):job?.stage;
  const importing=job?.kind==="import";
  const source:FlowStep={id:"source",title:importing?"Tệp CSV":"Bonbanh.com"};
  const steps=[source, ...(importing?flow.slice(3):flow)];
  const index=steps.findIndex(step=>step.id===stage);
  const activeTitle=steps[index]?.title;
  const stopping=job?.detail.cancel_requested===true;
  return <section className="panel pipeline-flow" aria-labelledby="flow-title">
    <div className="flow-heading">
      <div><h2 id="flow-title">Luồng thu thập dữ liệu</h2>
        <p>{job ? job.kind==="import"?"Nhập CSV":collectionMode[job.mode]
          : signedIn?"Chưa có đợt cập nhật dữ liệu.":"Đăng nhập để xem tiến độ của đợt cập nhật."}</p>
      </div>
      {job&&<div className="flow-summary"><strong aria-live="polite">{stopping?"Đang dừng":label(job.state)}{job.state==="running"&&activeTitle?" · "+activeTitle:""}</strong>
        {onStop&&<button className="stop-collection" disabled={busy||stopping} onClick={onStop}>
          {stopping?"Đang dừng…":"Dừng thu thập"}
        </button>}
      </div>}
    </div>
    <ol className={"flow-steps"+(importing?" flow-import":"")} aria-label="Các bước xử lý">
      {steps.map((step,position)=>{
        const state=!job?"idle":noNewListings&&position>index?"skipped":job.state==="done"||position<index?"done"
          : position===index&&job.state==="failed"?"failed"
          : position===index&&(job.state==="cancelled"||stopping)?"stopped"
          : position===index&&job.state==="running"?"running":"waiting";
        const progress=job&&step.counter?job.detail[step.counter] as Progress|undefined:undefined;
        const stateText={idle:"",done:"Hoàn tất",failed:"Gặp lỗi",running:"Đang thực hiện",waiting:"Đang chờ",skipped:"Bỏ qua",stopped:stopping?"Đang dừng":"Đã dừng"}[state];
        const next=position+1;
        const connection=(job?.state==="done"&&next<=index)||next<index?"passed":next===index&&job?.state==="running"&&!stopping?"energized"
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
          <div><h3>{step.title}</h3>
          {stateText&&<span className="flow-status">{stateText}</span>}
          {progress&&<div className="flow-counter">
            <progress aria-label={step.title} value={progress.done} max={progress.total||1}/>
            <span>{fmt(progress.done)} / {fmt(progress.total)} {step.unit}</span>
          </div>}
          </div>
        </li>;
      })}
    </ol>
    {typeof job?.detail.skipped_existing==="number"&&<p className="flow-results">
      {job.state==="done"&&typeof job.detail.added==="number"
        ? <strong>{fmt(job.detail.added)} tin mới</strong>
        : <strong>{fmt(job.detail.new_candidates as number)} tin mới phát hiện</strong>}
      <span>Bỏ qua {fmt(job.detail.skipped_existing)} tin đã có</span>
    </p>}
    {Number((job?.detail.details as {errors?:number}|undefined)?.errors)>0&&
      <p>Số trang chi tiết không tải được {fmt(Number((job?.detail.details as {errors:number}).errors))}</p>}
    {job?.state==="failed"&&typeof job.detail.error==="string"&&<p className="notice error" role="alert">{job.detail.error}
      {job.mode==="continuous"&&" Đợt quét chưa xác nhận mốc cập nhật."}</p>}
    {job?.state==="cancelled"&&<p className="notice">Đã dừng thu thập. Chọn Tiếp tục trong lịch sử để chạy tiếp từ checkpoint.</p>}
    {job?.state==="done"&&typeof job.detail.skipped_existing!=="number"&&typeof job.detail.added==="number"&&
      <p className="flow-results"><strong>{fmt(job.detail.added)} tin mới</strong></p>}
  </section>;
}

const calendarDay=(value:string)=>value.slice(0,10).split("-").reverse().join("/");

function CollectionCounts({job}:{job:Job}){
  const first=job.detail.window_start as string;
  const last=job.detail.window_end as string;
  const counts=job.detail.added_by_day as Record<string,number>;
  const days=new Set(Object.keys(counts));
  for(let offset=Date.parse(first);offset<=Date.parse(last);offset+=86_400_000){
    days.add(new Date(offset).toISOString().slice(0,10));
  }
  return <details><summary>Tin mới theo ngày</summary><div className="scroll"><table>
    <thead><tr><th scope="col">Ngày đăng</th><th scope="col">Tin bổ sung</th></tr></thead>
    <tbody>{[...days].sort().reverse().map(day=><tr key={day}><td>{calendarDay(day)}</td><td>{fmt(counts[day]??0)}</td></tr>)}
    {Number(job.detail.added_without_date)>0&&<tr><td>Chưa rõ ngày đăng</td><td>{fmt(Number(job.detail.added_without_date))}</td></tr>}
    </tbody></table></div></details>;
}

function JobHistory({jobs,busy,onResume}:{jobs:Job[];busy:boolean;onResume:(id:string)=>void}){
  return <section className="panel"><h2 id="job-history">Lịch sử tác vụ</h2>
    {!jobs.length?<p>Chưa có tác vụ.</p>:<div className="scroll"><table className="job-history" aria-labelledby="job-history">
      <thead><tr><th scope="col">Thời gian</th><th scope="col">Tác vụ</th><th scope="col">Trạng thái</th><th scope="col">Tin mới</th><th scope="col">Thao tác</th></tr></thead>
      <tbody>{jobs.map(job=>{
        const name=job.kind==="status"?"Kiểm tra xe đã bán":job.kind==="crawl"?collectionMode[job.mode]??label(job.kind):label(job.kind);
        const stopped=job.detail.cancel_requested===true;
        const added=job.state==="done"&&typeof job.detail.added==="number"?fmt(job.detail.added):"—";
        return <tr key={job.id}>
          <td><time dateTime={job.created}>{date(job.created)}</time></td>
          <td>{name}</td>
          <td><span className={"job-status "+job.state}>{stopped?"Đang dừng":label(job.state)}</span></td>
          <td className="job-count">{job.kind==="status"?(job.state==="done"?fmt(Number(job.detail.sold_confirmed))+" chuyển sang đã bán":"—"):added}
            {job.state==="done"&&typeof job.detail.window_start==="string"&&<CollectionCounts job={job}/>}
          </td>
          <td>{job.state!=="done"&&!stopped&&<button className="secondary" disabled={busy}
            aria-label={"Tiếp tục "+name+" "+date(job.created)} onClick={()=>onResume(job.id)}>Tiếp tục</button>}</td>
        </tr>;
      })}</tbody>
    </table></div>}
  </section>;
}

function App(){
  const readView=()=>location.pathname==="/market"?"dashboard":location.pathname.slice(1)||"dashboard";
  const [view,setView]=useState(readView);
  const [dashboardFilters,setDashboardFilters]=useState<Record<string,string>>({});
  const [listingFilters,setListingFilters]=useState<Record<string,string>>({});
  const [listingOptions,setListingOptions]=useState<Market["options"]>({});
  const [vehicle,setVehicle]=useState<Record<string,string>>({});
  const [features,setFeatures]=useState<Record<string,string>>({});
  const [asking,setAsking]=useState("");
  const [market,setMarket]=useState<Market>();
  const [vehicleOptions,setVehicleOptions]=useState<Market["options"]>({});
  const [result,setResult]=useState<Comparison>();
  const [pred,setPred]=useState<Prediction>();
  const [list,setList]=useState<Page>();
  const [search,setSearch]=useState("");
  const [sort,setSort]=useState("recorded_at");
  const [dateBasis,setDateBasis]=useState("recorded_at");
  const [dateFrom,setDateFrom]=useState("");
  const [dateTo,setDateTo]=useState("");
  const invalidDates=Boolean(dateFrom&&dateTo&&dateFrom>dateTo);
  const [page,setPage]=useState(1);
  const [revision,setRevision]=useState(0);
  const [refresh,setRefresh]=useState(0);
  const [jobs,setJobs]=useState<Job[]>([]);
  const [overviewJob,setOverviewJob]=useState<Pick<Job,"id"|"state"|"detail">|null>(null);
  const [overviewLogin,setOverviewLogin]=useState(false);
  const [checkpoint,setCheckpoint]=useState("");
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
    api<Market>("/market?"+query(dashboardFilters),{signal:controller.signal}).then(setMarket)
      .catch(problem=>{if(problem.name!=="AbortError")fail(problem);});
    return ()=>controller.abort();
  },[dashboardFilters,revision]);
  useEffect(()=>{
    if(view!=="listings")return;
    const controller=new AbortController();
    api<Market>("/market?"+query(listingFilters),{signal:controller.signal})
      .then(data=>setListingOptions(data.options))
      .catch(problem=>{if(problem.name!=="AbortError")fail(problem);});
    return ()=>controller.abort();
  },[view,listingFilters,revision]);
  useEffect(()=>{
    if(view!=="compare"&&view!=="predict")return;
    const controller=new AbortController();
    api<Market>("/market?"+query(vehicle),{signal:controller.signal}).then(data=>setVehicleOptions(data.options))
      .catch(problem=>{if(problem.name!=="AbortError")fail(problem);});
    return ()=>controller.abort();
  },[vehicle,view,revision]);
  useEffect(()=>{
    if(view!=="listings"||invalidDates)return;
    const controller=new AbortController();
    const timer=setTimeout(()=>api<Page>("/listings?"+query({...listingFilters,search,
      sort:sort==="oldest"?"recorded_at":sort,desc:sort==="oldest"?"false":"true",
      date_from:dateFrom,date_to:dateTo,date_basis:dateBasis,page:String(page)}),{signal:controller.signal})
      .then(setList).catch(problem=>{if(problem.name!=="AbortError")fail(problem);}),180);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[view,listingFilters,search,sort,dateFrom,dateTo,dateBasis,invalidDates,page,revision]);
  useEffect(()=>{
    if(view==="models")api<Registry>("/models").then(setModels).catch(fail);
    if(!key||(view!=="pipeline"&&view!=="models"))return;
    let stopped=false;
    const options={headers:{Authorization:"Bearer "+key}};
    const load=()=>{
      api<Job[]>("/admin/jobs",options).then(rows=>{if(!stopped)setJobs(rows);})
        .catch(problem=>{if(!stopped)fail(problem);});
      if(view==="pipeline")api<{checkpoint:string}>("/admin/crawl-checkpoint",options)
        .then(data=>{if(!stopped)setCheckpoint(data.checkpoint);})
        .catch(problem=>{if(!stopped)fail(problem);});
    };
    load();
    const timer=setInterval(()=>{load();if(view==="models")api<Registry>("/models").then(setModels).catch(fail);},2500);
    return ()=>{stopped=true;clearInterval(timer);};
  },[view,key,refresh,revision]);
  useEffect(()=>{
    if(view!=="dashboard")return;
    const controller=new AbortController();
    const load=()=>api<Pick<Job,"id"|"state"|"detail">|null>("/status-check",{signal:controller.signal})
      .then(data=>{if(!controller.signal.aborted)setOverviewJob(data);})
      .catch(problem=>{if(!controller.signal.aborted)fail(problem);});
    load();
    const timer=setInterval(load,3000);
    return ()=>{controller.abort();clearInterval(timer);};
  },[view,refresh]);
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
  const changeField=(name:string,value:string)=>(current:Record<string,string>)=>{
      const next={...current,[name]:value};
      if(name==="brand"){delete next.model;delete next.trim;}
      if(name==="model")delete next.trim;
      return next;
  };
  const updateVehicle=(name:string,value:string)=>{
    setVehicle(changeField(name,value));setResult(undefined);setPred(undefined);setSample(undefined);
  };
  const inListings=view==="listings";
  const filters=inListings?listingFilters:dashboardFilters;
  const filterOptions=inListings?listingOptions:market?.options;
  const updateReportFilter=(name:string,value:string)=>{
    if(inListings){setListingFilters(changeField(name,value));setPage(1);}
    else{setDashboardFilters(changeField(name,value));}
  };
  const resetReportFilters=()=>{
    if(inListings){setListingFilters({});setSearch("");setDateFrom("");setDateTo("");setPage(1);}
    else{setDashboardFilters({});}
  };
  const active=jobs.some(job=>job.state==="queued"||job.state==="running");
  const isDataJob=(job:Job)=>job.kind==="crawl"||job.kind==="import";
  const latestDataJob=jobs.find(job=>isDataJob(job)&&(job.state==="queued"||job.state==="running"))
    ?? jobs.find(isDataJob);
  const collecting=jobs.find(job=>job.kind==="crawl"&&(job.state==="queued"||job.state==="running"));
  const statusCheck=jobs.find(job=>job.kind==="status");
  const statusProgress=statusCheck?.detail.details as {done:number;total:number}|undefined;
  const checkingStatus=statusCheck?.state==="queued"||statusCheck?.state==="running";
  const statusChecked=Number(statusCheck?.detail.checked??0);
  const statusTotal=Number(statusCheck?.detail.status_total??0);
  const overviewRunning=overviewJob?.state==="queued"||overviewJob?.state==="running";
  const overviewResumable=overviewJob?.state==="failed"||overviewJob?.state==="cancelled";
  const overviewDetail=overviewJob?.detail;
  const overviewBatch=overviewDetail?.details as {done:number;errors?:number}|undefined;
  const overviewTotal=Number(overviewDetail?.status_total??0)+Number(overviewDetail?.missing_urls??0);
  const overviewDone=Number(overviewDetail?.checked??0)+(overviewBatch?.done??0);
  const overviewUnknown=Number(overviewDetail?.unverifiable??0)+(overviewBatch?.errors??0)+Number(overviewDetail?.missing_urls??0);
  const overviewRate=Number(overviewDetail?.rate??0);
  const overviewMinutes=overviewRate>0?Math.ceil(Math.max(0,overviewTotal-overviewDone)/overviewRate/60):null;
  const startOverviewCheck=()=>manage(overviewJob&&overviewResumable
      ? "/admin/resume/"+overviewJob.id : "/admin/status-checks");
  const title=nav.find(([path])=>path===view)?.[1]??"Tổng quan";
  return <div className="shell"><aside className="sidebar"><a className="identity" href="/dashboard"><span className="mark" aria-hidden="true">B</span><span>Bonbanh<span className="identity-sub">Analytics · DS111</span></span></a>
    <nav aria-label="Điều hướng">{nav.map(([path,name])=><a href={"/"+path} key={path} aria-current={view===path?"page":undefined} onClick={event=>{event.preventDefault();go(path);}}>{name}</a>)}</nav>
    <a className="source" href="https://bonbanh.com/oto" target="_blank" rel="noreferrer">Nguồn dữ liệu · Bonbanh.com ↗</a>
  </aside><main className={view==="dashboard"?"dashboard-main":undefined}><header><h1>{title}</h1>
  {market&&<div className="metadata"><span>Cập nhật dữ liệu lần cuối</span><time dateTime={market.meta.updated}>{/^\d{4}-\d{2}-\d{2}$/.test(market.meta.updated)?market.meta.updated.split("-").reverse().join("/"):date(market.meta.updated)}</time>
    {view==="dashboard"&&<button className="secondary" disabled={busy||Boolean(key&&overviewRunning)}
      onClick={()=>key?startOverviewCheck():setOverviewLogin(true)}>
      {overviewRunning&&!key?"Đăng nhập quản trị":overviewResumable?"Tiếp tục kiểm tra":"↻ Cập nhật trạng thái"}</button>}
    {view==="dashboard"&&key&&overviewRunning&&overviewJob&&<button className="secondary"
      disabled={busy||overviewDetail?.cancel_requested===true}
      onClick={()=>manage("/admin/jobs/"+overviewJob.id+"/stop")}>Dừng</button>}
    </div>}</header>
  {view==="dashboard"&&overviewLogin&&!key&&<form className="panel toolbar" onSubmit={async event=>{
    event.preventDefault();
    try{await api<Job[]>("/admin/jobs",{headers:{Authorization:"Bearer "+secret}});setKey(secret);setSecret("");setError("");}
    catch(problem){fail(problem);}
  }}><label>Mật khẩu quản trị<input required type="password" value={secret} onChange={event=>setSecret(event.target.value)}/></label>
    <button>Đăng nhập</button><button type="button" className="secondary" onClick={()=>{setOverviewLogin(false);setSecret("");}}>Hủy</button>
  </form>}
  {view==="dashboard"&&overviewJob&&<div className="notice" aria-live="polite">
    <strong>{overviewRunning?"Đang kiểm tra trạng thái":overviewResumable?"Lượt kiểm tra đang dừng":"Kết quả lượt kiểm tra"}</strong>
    {overviewTotal>0&&<> · {fmt(overviewDone)}/{fmt(overviewTotal)} tin đã đọc · {fmt(100*overviewDone/overviewTotal)}%</>}
    {" · "}{fmt(Number(overviewDetail?.sold_confirmed??0))} tin mới xác nhận đã bán
    {overviewUnknown>0&&<> · {fmt(overviewUnknown)} tin chưa xác minh</>}
    {typeof overviewDetail?.source_retry_at==="string"&&<> · Nguồn yêu cầu chờ đến {date(overviewDetail.source_retry_at)}</>}
    {overviewRunning&&overviewRate>0&&<> · {fmt(overviewRate)} tin/giây{overviewMinutes!==null&&" · Ước tính "+fmt(overviewMinutes)+" phút còn lại"}</>}
    {overviewJob.state==="done"&&overviewDetail?.target_met===false&&<> · Chưa đạt mục tiêu xác minh toàn bộ dưới 20 phút</>}
  </div>}
  {error&&<p role="alert" className="notice error">{error}</p>}{note&&<p role="status" className="notice">{note}</p>}
  {(view==="dashboard"||inListings)&&filterOptions&&<details key={view} className="panel report-filters" open={inListings}><summary>{inListings?"Bộ lọc dữ liệu":"Bộ lọc tổng quan"}</summary><div className="filters">{Object.entries(filterOptions).map(([key,options])=><label key={key}>{names[key]}<select value={filters[key]??""} onChange={event=>updateReportFilter(key,event.target.value)}><option value="">Tất cả</option>{Array.from(new Set([...(filters[key]?[filters[key]]:[]),...options])).map(value=><option key={value} value={value}>{label(value)}</option>)}</select></label>)}<button className="secondary" onClick={resetReportFilters}>Bỏ lọc</button></div></details>}
  {view==="dashboard"&&market&&<MarketReport market={market} onFilter={(key,name)=>setDashboardFilters(current=>changeField(key,current[key]===name?"":name)(current))}/>}
  {(view==="compare"||view==="predict")&&<><form className="panel" onSubmit={submit}><div className="report-action"><h2>Thông số xe</h2>{view==="predict"&&<button type="button" className="secondary" disabled={busy||!Object.keys(features).length} onClick={demo}>Lấy mẫu ngẫu nhiên</button>}</div>
  {view==="predict"&&sample&&<p className="demo-source">Mẫu từ tin {sample.listing_id} · Giá rao {fmt(sample.price_vnd/1e6)} triệu ₫</p>}
  <fieldset className="filters" disabled={busy}>{(view==="compare"?["brand","model","trim","year","mileage_km"]:Object.keys(features)).map(name=><label key={name}>{features[name]??names[name]??name}<input value={vehicle[name]??""} list={vehicleOptions[name]?"choices-"+name:undefined} type={["year","mileage_km","seats","doors","engine_l"].includes(name)?"number":"text"} min="0" step={name==="engine_l"?"0.01":undefined} onChange={event=>updateVehicle(name,event.target.value)}/>{vehicleOptions[name]&&<datalist id={"choices-"+name}>{vehicleOptions[name].map(value=><option key={value} value={value}/>)}</datalist>}</label>)}
  {view==="compare"&&<label>Giá dự kiến (triệu ₫)<input type="number" min="0" value={asking} onChange={event=>{setAsking(event.target.value);setResult(undefined);}}/></label>}
  <button disabled={busy}>{busy?"Đang xử lý…":view==="compare"?"So sánh giá":"Dự đoán giá"}</button></fieldset></form>
  {view==="compare"&&result&&<Comparable result={result}/>}
  {view==="predict"&&pred&&<><div className="kpis"><div><small>Giá rao dự đoán</small><strong>{fmt(pred.price)} triệu ₫</strong></div><div><small>Giá cơ sở SHAP</small><strong>{fmt(pred.base)} triệu ₫</strong></div><div><small>Phiên bản model</small><strong>{pred.version.slice(0,12)}</strong></div></div><Chart title="Đóng góp của biến vào giá dự đoán" points={pred.shap.slice(0,10).map(([name,value])=>({name:features[name]??name,value}))} horizontal unit=" triệu ₫"/><Comparable result={pred.market}/></>}</>}
  {view==="listings"&&<section className="panel"><div className="toolbar">
    <label>Tìm tin<input type="search" value={search} onChange={event=>{setSearch(event.target.value);setPage(1);}}/></label>
    <label>Lọc theo<select value={dateBasis} onChange={event=>{setDateBasis(event.target.value);setPage(1);}}>
      <option value="recorded_at">Ngày ghi nhận</option><option value="posted_date">Ngày đăng</option>
    </select></label>
    <label>Từ ngày<input type="date" value={dateFrom} max={dateTo||undefined} onChange={event=>{setDateFrom(event.target.value);setPage(1);}}/></label>
    <label>Đến ngày<input type="date" value={dateTo} min={dateFrom||undefined} onChange={event=>{setDateTo(event.target.value);setPage(1);}}/></label>
    <label>Sắp xếp<select value={sort} onChange={event=>{setSort(event.target.value);setPage(1);}}>
      <option value="recorded_at">Ghi nhận mới nhất</option><option value="oldest">Ghi nhận cũ nhất</option><option value="posted_date">Đăng mới nhất</option><option value="listing_id">Mã tin</option><option value="price_vnd">Giá giảm dần</option><option value="year">Năm sản xuất mới nhất</option><option value="mileage_km">Số km giảm dần</option>
    </select></label>
  </div>
  {invalidDates&&<p role="alert" className="notice error">Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.</p>}
  {list&&!invalidDates&&<><Listings rows={list.rows} onPick={row=>api<Row>("/listings/"+row.listing_id).then(setSelected).catch(fail)}/><div className="toolbar table-pages"><button className="secondary" disabled={page<=1} onClick={()=>setPage(page-1)}>Trang trước</button><span>Trang {page} · {fmt(list.total)} tin</span><button className="secondary" disabled={page*25>=list.total} onClick={()=>setPage(page+1)}>Trang sau</button></div></>}</section>}
  {view==="listings"&&selected&&<ListingDetail row={selected} features={features} onClose={()=>setSelected(undefined)}/>}
  {(view==="pipeline"||view==="models")&&!key&&<form className="panel toolbar" onSubmit={async event=>{event.preventDefault();setError("");try{setJobs(await api<Job[]>("/admin/jobs",{headers:{Authorization:"Bearer "+secret}}));setKey(secret);setSecret("");}catch(problem){fail(problem);}}}><label>Mật khẩu quản trị<input required type="password" value={secret} onChange={event=>setSecret(event.target.value)}/></label><button>Đăng nhập</button></form>}
  {view==="models"&&key&&<div className="toolbar"><button className="secondary" onClick={()=>{setKey("");setJobs([]);}}>Đăng xuất</button></div>}
  {view==="pipeline"&&key&&<section className="panel pipeline-actions">
    <div className="toolbar">
      <button disabled={busy||active} onClick={()=>manage("/admin/jobs/crawl")}>Bổ sung tin mới</button>
      <button disabled={busy||active} onClick={()=>manage("/admin/status-checks")}>Kiểm tra xe đã bán</button>
      {checkingStatus&&<button className="secondary" disabled={busy||statusCheck.detail.cancel_requested===true}
        onClick={()=>manage("/admin/jobs/"+statusCheck.id+"/stop")}>Dừng kiểm tra</button>}
      <button className="secondary pipeline-signout" onClick={()=>{setKey("");setJobs([]);}}>Đăng xuất</button>
    </div>
    {checkpoint&&<p>Mốc thu thập <strong>{date(checkpoint)}</strong>
      {typeof latestDataJob?.detail.scan_from==="string"&&typeof latestDataJob.detail.scan_to==="string"&&
        <> · Đợt gần nhất {calendarDay(latestDataJob.detail.scan_from)} – {calendarDay(latestDataJob.detail.scan_to)}</>}
    </p>}
    <p>Tổng quan cập nhật sau mỗi nhóm tin đã kiểm tra.</p>
    {checkingStatus&&<p role="status">{statusTotal
      ? fmt(statusChecked+(statusProgress?.done??0))+" / "+fmt(statusTotal)+" tin đã kiểm tra"
      : "Đang chuẩn bị toàn bộ danh sách"}
      {" · "}{fmt(Number(statusCheck.detail.sold_confirmed??0))} đã chuyển sang đã bán
    </p>}
    {statusCheck?.state==="done"&&<p>
      Lượt gần nhất · {fmt(statusChecked)} tin đã kiểm tra ·
      {" "}<strong>{fmt(Number(statusCheck.detail.sold_confirmed))} chuyển sang đã bán</strong> ·
      {" "}{fmt(Number(statusCheck.detail.unverifiable))} chưa xác minh được
    </p>}
    {Number(statusCheck?.detail.missing_urls??0)>0&&<p>{fmt(Number(statusCheck?.detail.missing_urls))} tin thiếu liên kết gốc.</p>}
    {statusCheck?.state==="failed"&&<p className="notice error" role="alert">{String(statusCheck.detail.error??"Đợt kiểm tra gặp lỗi.")}</p>}
    <details><summary>Nhập CSV và tùy chọn thu thập</summary>
      <div className="toolbar">
        <label>Chế độ nhập<select value={mode} onChange={event=>setMode(event.target.value)}><option value="incremental">Bổ sung</option><option value="full">Thay toàn bộ</option></select></label>
        <label>Tệp CSV<input type="file" accept=".csv,text/csv" onChange={event=>setFile(event.target.files?.[0])}/></label>
        <button disabled={!file||busy||active} onClick={()=>manage("/admin/import?mode="+mode,file)}>Nhập CSV</button>
        <button className="secondary" disabled={busy||active} onClick={()=>{
          if(window.confirm("Thay dữ liệu hiện tại bằng kết quả của lần thu thập mới?"))manage("/admin/jobs/crawl?mode=full");
        }}>Thu thập và thay dữ liệu</button>
      </div>
    </details>
  </section>}
  {view==="pipeline"&&<PipelineFlow job={latestDataJob} signedIn={Boolean(key)} busy={busy}
    onStop={key&&collecting?()=>manage("/admin/jobs/"+collecting.id+"/stop"):undefined}/>}
  {view==="pipeline"&&key&&<JobHistory jobs={jobs} busy={busy||active} onResume={id=>manage("/admin/resume/"+id)}/>}
  {view==="models"&&models&&<section className="panel"><div className="toolbar"><h2>Phiên bản model</h2>{key&&<button disabled={busy||active} onClick={()=>manage("/admin/jobs/train")}>Huấn luyện model mới</button>}</div>{key&&jobs.find(job=>job.kind==="train")&&<p>Tác vụ gần nhất · {label(jobs.find(job=>job.kind==="train")!.state)} · {label(jobs.find(job=>job.kind==="train")!.stage)}</p>}<div className="scroll"><table><thead><tr><th>Phiên bản</th><th>MAE (triệu ₫)</th><th>RMSE (triệu ₫)</th><th>R²</th><th>Trạng thái</th></tr></thead><tbody>{models.models.map(model=><tr key={model.version}><td>{model.version}</td><td>{fmt(model.metrics.mae)}</td><td>{fmt(model.metrics.rmse)}</td><td>{fmt(model.metrics.r2)}</td><td>{model.version===models.active?"Đang dùng":key?<button disabled={busy} onClick={()=>manage("/admin/models/"+model.version+"/activate")}>Kích hoạt</button>:"Sẵn sàng"}</td></tr>)}</tbody></table></div></section>}
  {!market&&!error&&<p role="status">Đang tải dữ liệu thị trường…</p>}
  </main></div>;
}
createRoot(document.getElementById("root")!).render(<App/>);
