import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile, FileBlob } from '@oai/artifact-tool';

const dir=path.resolve(process.argv[2]);
const payload=JSON.parse(await fs.readFile(path.join(dir,'workbook_payload.json'),'utf8'));
const outputDir=path.join(dir,'outputs','merged_v1');
await fs.mkdir(outputDir,{recursive:true});
const wb=Workbook.create({defaultFont:'Microsoft YaHei'});
const colName=n=>{let s='';for(n++;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;};
const safe=v=>typeof v==='string'&&v.startsWith('=')?"'"+v:v??'';
for(let s=0;s<payload.sheets.length;s++){
 const spec=payload.sheets[s],rows=spec.rows;
 const columns=spec.columns||[...new Set(rows.flatMap(r=>Object.keys(r)))];
 const sheet=wb.worksheets.add(spec.name);
 if(columns.length===0)continue;
 const last=colName(columns.length-1),count=rows.length+1;
 sheet.getRange(`A1:${last}1`).values=[columns];
 for(let start=0;start<rows.length;start+=250){
  const batch=rows.slice(start,start+250).map(r=>columns.map(c=>safe(r[c])));
  sheet.getRangeByIndexes(start+1,0,batch.length,columns.length).values=batch;
 }
 const used=sheet.getRange(`A1:${last}${Math.max(1,count)}`);
 used.format.font={name:'Microsoft YaHei',size:10,color:'#17212B'};
 used.format.verticalAlignment='center';
 used.format.rowHeight=21;
 used.format.columnWidth=22;
 sheet.getRange(`A1:${last}1`).format={fill:'#E8EEF5',font:{name:'Microsoft YaHei',bold:true,size:10,color:'#17212B'},wrapText:true,horizontalAlignment:'center',rowHeight:34};
 for(let c=0;c<columns.length;c++){
  const name=columns[c];
  const range=sheet.getRange(`${colName(c)}1:${colName(c)}${Math.max(1,count)}`);
  range.format.columnWidth=name==='职位描述'?85:name.includes('片段')||name.includes('依据')||name.includes('说明')?58:name.includes('SHA256')?30:name.includes('职位标题')?44:name==='处理记录ID'?29:name==='文件'?42:name==='指标'?28:22;
  // Identifiers and original salary/date fields remain literal text.
  if(rows.length){
   const body=sheet.getRange(`${colName(c)}2:${colName(c)}${count}`);
   if(name.includes('数量')||name==='记录数'||name==='采用来源行号'||name==='快照数'||name==='输出Excel行号'){
    body.format.numberFormat='0';body.format.horizontalAlignment='right';
   }else{body.format.numberFormat='@';body.format.horizontalAlignment='left';}
  }
 }
 if(rows.length){const table=sheet.tables.add(`A1:${last}${count}`,true,`JobTable${s+1}`);table.showFilterButton=true;}
 sheet.freezePanes.freezeRows(1);
 console.log('sheet',spec.name,rows.length,columns.length);
}
wb.recalculate();
const output=path.join(outputDir,payload.output_file);
await (await SpreadsheetFile.exportXlsx(wb)).save(output);
console.log('saved',output);
const reopened=await SpreadsheetFile.importXlsx(await FileBlob.load(output));
for(const spec of payload.sheets){
 const sh=reopened.worksheets.getItem(spec.name);
 const values=sh.getRange('A1:B2').values;
 console.log('reopen',spec.name,JSON.stringify(values).slice(0,140));
}
const previews=[];
for(const spec of payload.sheets){
 try{
  const range=spec.name==='处理汇总'?'A1:B9':spec.name==='输入清单'?'A1:C7':spec.name==='分类变化'?'B1:D5':'B1:F5';
  const blob=await reopened.render({sheetName:spec.name,range,scale:1.3,format:'png'});
  const target=path.join(dir,`preview_${spec.name}.png`);
  await fs.writeFile(target,new Uint8Array(await blob.arrayBuffer()));previews.push(target);
 }catch(e){console.log('preview_unavailable',spec.name,String(e).slice(0,200));}
}
await fs.writeFile(path.join(dir,'export_report.json'),JSON.stringify({output,sheets:payload.sheets.map(s=>({name:s.name,rows:s.rows.length})),previews},null,2));
