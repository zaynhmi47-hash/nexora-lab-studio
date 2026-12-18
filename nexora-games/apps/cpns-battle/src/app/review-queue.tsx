import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { getQuestionById } from "@/lib/question-bank";
import { getReviewCards, type ReviewCard } from "@/lib/review-store";
import { hydrateApprovedQuestions } from "@/lib/question-content-store";

const C={bg:"#08111F",panel:"#101D2E",line:"#263B52",ink:"#F4F8FC",muted:"#91A4B8",cyan:"#55D6E8",mint:"#55D6A5",amber:"#F5C66B",red:"#F28C8C"};
function dateLabel(value:number){return new Date(value).toLocaleDateString("id-ID",{day:"numeric",month:"short",year:"numeric"});}
function Card({item,now,onStart}:{item:ReviewCard;now:number;onStart:()=>void}){
 const overdue=item.dueAt<new Date(new Date(now).setHours(0,0,0,0)).getTime();
 return <View style={s.card}>
  <View style={s.row}><Text style={s.tag}>{item.category}</Text><Text style={[s.status,{color:overdue?C.red:item.lastScore<60?C.amber:C.cyan}]}>{overdue?"TERTUNDA":item.lastScore<60?"PERLU PENGUATAN":"JATUH TEMPO"}</Text></View>
  <Text style={s.cardTitle}>{item.subtopic||item.topic}</Text><Text style={s.meta}>{item.topic}{item.indicatorTitle?" · "+item.indicatorTitle:""}</Text>
  <View style={s.row}><Text style={s.meta}>Skor terakhir {item.lastScore}% · {item.reviewCount} kali ditinjau</Text><Text style={s.meta}>{dateLabel(item.dueAt)}</Text></View>
  <Pressable onPress={onStart} style={s.button}><Text style={s.buttonText}>Ulangi soal ini →</Text></Pressable>
 </View>;
}
export default function ReviewQueueScreen(){
 const router=useRouter();const[cards,setCards]=useState<ReviewCard[]>([]);const[loading,setLoading]=useState(true);const[error,setError]=useState("");const[now,setNow]=useState(Date.now());
 const refresh=useCallback(()=>{let active=true;setLoading(true);setError("");void(async()=>{try{await hydrateApprovedQuestions();const items=await getReviewCards();if(active){setCards(items);setNow(Date.now());}}catch{if(active)setError("Jadwal pengulangan tidak dapat dibaca dari penyimpanan perangkat.");}finally{if(active)setLoading(false);}})();return()=>{active=false;};},[]);
 useFocusEffect(refresh);
 const due=cards.filter(card=>card.dueAt<=now).sort((a,b)=>a.dueAt-b.dueAt);
 const upcoming=cards.filter(card=>card.dueAt>now).sort((a,b)=>a.dueAt-b.dueAt).slice(0,8);
 const start=(item:ReviewCard)=>{const question=getQuestionById(item.questionId);if(!question){setError("Soal ini tidak tersedia di bank soal aktif. Periksa status konten pada Pengelolaan Bank Soal.");return;}router.push({pathname:"/(tabs)/practice",params:{questionId:item.questionId}});};
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page}>
  <Pressable onPress={()=>router.back()}><Text style={s.back}>‹ Kembali</Text></Pressable>
  <Text style={s.kicker}>SPACED REPETITION</Text><Text style={s.title}>Antrean pengulangan</Text>
  <Text style={s.subtitle}>Soal dijadwalkan kembali berdasarkan proporsi poin terakhir. Jawaban parsial TKP tetap dihitung sebagai tingkat penguasaan, bukan dianggap salah total.</Text>
  <View style={s.metrics}><Metric label="JATUH TEMPO" value={String(due.length)}/><Metric label="MENDATANG" value={String(cards.length-due.length)}/><Metric label="PERLU PENGUATAN" value={String(cards.filter(x=>x.lastScore<60).length)}/></View>
  {loading?<Text style={s.body}>Memuat jadwal pengulangan...</Text>:null}{error?<Text style={s.error}>{error}</Text>:null}
  {!loading&&!cards.length?<View style={s.empty}><Text style={s.cardTitle}>Belum ada soal terjadwal</Text><Text style={s.body}>Selesaikan latihan. Sistem akan menyimpan soal yang dijawab dan menentukan waktu pengulangan berikutnya.</Text><Pressable onPress={()=>router.push("/(tabs)/practice")}><Text style={s.link}>Mulai latihan →</Text></Pressable></View>:null}
  {!loading&&due.length>0?<><Text style={s.section}>Perlu diulang sekarang</Text>{due.map(item=><Card key={item.questionId} item={item} now={now} onStart={()=>start(item)}/>)}</>:null}
  {!loading&&cards.length>0&&due.length===0?<View style={s.empty}><Text style={s.cardTitle}>Tidak ada pengulangan yang jatuh tempo</Text><Text style={s.body}>Jadwal berikutnya: {upcoming[0]?dateLabel(upcoming[0].dueAt):"belum tersedia"}. Kembali saat jadwal tiba untuk memperkuat retensi.</Text></View>:null}
  {!loading&&upcoming.length>0?<><Text style={s.section}>Jadwal berikutnya</Text>{upcoming.map(item=><View key={item.questionId} style={s.upcoming}><View style={s.row}><Text style={s.cardTitle}>{item.subtopic||item.topic}</Text><Text style={s.value}>{dateLabel(item.dueAt)}</Text></View><Text style={s.meta}>{item.category} · skor terakhir {item.lastScore}% · interval {item.intervalDays} hari</Text></View>)}</>:null}
  <Text style={s.footer}>Interval: capaian di bawah 40% diulang 1 hari; 40–59% 2 hari; 60–79% 3 hari; capaian minimal 80% memakai interval bertahap 4, 7, 14, hingga 30 hari setelah pengulangan konsisten. Ini heuristik awal dan dapat disetel setelah evaluasi data nyata.</Text>
 </ScrollView></SafeAreaView>;
}
function Metric({label,value}:{label:string;value:string}){return <View style={s.metric}><Text style={s.metricLabel}>{label}</Text><Text style={s.metricValue}>{value}</Text></View>}
const s=StyleSheet.create({safe:{flex:1,backgroundColor:C.bg},page:{padding:19,paddingBottom:36},back:{color:C.cyan,fontSize:10,fontWeight:"900",marginBottom:18},kicker:{color:C.cyan,fontSize:8,fontWeight:"900",letterSpacing:1.4},title:{color:C.ink,fontSize:25,fontWeight:"900",marginTop:7},subtitle:{color:C.muted,fontSize:10,lineHeight:17,marginTop:7},metrics:{flexDirection:"row",gap:7,marginTop:15},metric:{flex:1,backgroundColor:"#143448",borderWidth:1,borderColor:"#2D6575",borderRadius:12,padding:11,minHeight:68},metricLabel:{color:C.muted,fontSize:7,fontWeight:"900"},metricValue:{color:C.ink,fontSize:21,fontWeight:"900",marginTop:8},section:{color:C.ink,fontSize:14,fontWeight:"900",marginTop:23,marginBottom:10},card:{backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:14,padding:13,marginBottom:9},row:{flexDirection:"row",justifyContent:"space-between",alignItems:"center",gap:8},tag:{color:C.cyan,fontSize:8,fontWeight:"900",backgroundColor:"#183647",paddingHorizontal:8,paddingVertical:5,borderRadius:6},status:{fontSize:7,fontWeight:"900",letterSpacing:.8},cardTitle:{color:C.ink,fontSize:11,fontWeight:"900",marginTop:9},meta:{color:C.muted,fontSize:8,lineHeight:14,marginTop:6},button:{alignSelf:"flex-start",backgroundColor:C.cyan,borderRadius:9,paddingHorizontal:12,paddingVertical:9,marginTop:12},buttonText:{color:"#06212B",fontSize:9,fontWeight:"900"},upcoming:{backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:11,padding:12,marginBottom:8},value:{color:C.cyan,fontSize:8,fontWeight:"900"},empty:{backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:13,padding:15,marginTop:18},body:{color:C.muted,fontSize:9,lineHeight:16,marginTop:7},link:{color:C.cyan,fontSize:10,fontWeight:"900",marginTop:12},error:{color:C.red,fontSize:9,marginTop:12},footer:{color:"#657B90",fontSize:8,lineHeight:14,marginTop:17}});
