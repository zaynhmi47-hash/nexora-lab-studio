import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { getQuestions } from "@/lib/question-bank";
import { analyzeCurriculumMapping, mapQuestionToIndicator, type IndicatorCoverage } from "@/lib/curriculum-blueprint";
import { getPracticeSummary, getPracticeAttempts, type PracticeSummary, type PracticeAttempt } from "@/lib/progress-store";
import { hydrateApprovedQuestions } from "@/lib/question-content-store";

const C={bg:"#08111F",panel:"#101D2E",line:"#263B52",ink:"#F4F8FC",muted:"#91A4B8",cyan:"#55D6E8",mint:"#55D6A5",amber:"#F5C66B",red:"#F28C8C"};
type FocusItem=IndicatorCoverage & {score:number|null;attempts:number;priority:number};
const EMPTY:PracticeSummary={attempts:0,questionsAnswered:0,topScoreAnswers:0,points:0,maxPoints:0,accuracy:0,recentAttempts:[],categoryPerformance:[],topicPerformance:[],subtopicPerformance:[],scoreTrend:[]};
function buildFocusItems(attempts:PracticeAttempt[]):FocusItem[]{
 const mapping=analyzeCurriculumMapping(getQuestions());
 const totals=new Map<string,{points:number;maxPoints:number;attempts:number}>();
 for(const attempt of attempts){
  for(const result of attempt.questionResults??[]){
   const indicator=mapQuestionToIndicator(result);
   if(!indicator)continue;
   const current=totals.get(indicator.id)??{points:0,maxPoints:0,attempts:0};
   current.points+=result.points;current.maxPoints+=result.maxPoints;current.attempts+=1;
   totals.set(indicator.id,current);
  }
 }
 return mapping.indicators.map(indicator=>{
  const total=totals.get(indicator.id);
  const attemptsCount=total?.attempts??0;
  const score=total&&total.maxPoints?Math.round(total.points/total.maxPoints*100):null;
  const gap=Math.max(0,indicator.targetQuestions-indicator.questionCount);
  const priority=score===null?(indicator.questionCount===0?5:3+gap/Math.max(1,indicator.targetQuestions)):(100-score)/20+gap/Math.max(1,indicator.targetQuestions);
  return {...indicator,score,attempts:attemptsCount,priority};
 }).sort((a,b)=>b.priority-a.priority||a.questionCount-b.questionCount);
}
export default function AdaptivePracticeScreen(){
 const router=useRouter();
 const [items,setItems]=useState<FocusItem[]>([]);
 const [summary,setSummary]=useState(EMPTY);
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState("");
 useFocusEffect(useCallback(()=>{
  let active=true;setLoading(true);setError("");
  void (async()=>{try{await hydrateApprovedQuestions();const [nextSummary,attempts]=await Promise.all([getPracticeSummary(),getPracticeAttempts()]);if(!active)return;setSummary(nextSummary);setItems(buildFocusItems(attempts));}catch{if(active)setError("Data latihan tidak dapat dimuat dari penyimpanan perangkat.");}finally{if(active)setLoading(false);}})();
  return()=>{active=false;};
 },[]));
 const attempted=items.filter(item=>item.score!==null);
 const unattempted=items.filter(item=>item.score===null);
 const start=(item:FocusItem)=>router.push({pathname:"/(tabs)/practice",params:{indicatorId:item.id}});
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page}>
  <Pressable onPress={()=>router.back()}><Text style={s.back}>‹ Kembali</Text></Pressable>
  <Text style={s.kicker}>PERSONALIZED LEARNING</Text><Text style={s.title}>Latihan adaptif</Text>
  <Text style={s.subtitle}>Prioritas latihan dihitung dari hasil per subtopik, topik, atau kategori, lalu dipadukan dengan kesenjangan cakupan blueprint kompetensi.</Text><Pressable onPress={()=>router.push("/competency-mastery")} style={s.masteryLink}><Text style={s.masteryLinkText}>◎ Buka penguasaan kompetensi & jalur belajar →</Text></Pressable>
  <View style={s.summary}><View style={s.summaryCell}><Text style={s.label}>SESI TERSIMPAN</Text><Text style={s.value}>{summary.attempts}</Text></View><View style={s.summaryCell}><Text style={s.label}>AKURASI TOTAL</Text><Text style={s.value}>{summary.attempts?summary.accuracy+"%":"—"}</Text></View><View style={s.summaryCell}><Text style={s.label}>AREA TERUKUR</Text><Text style={s.value}>{attempted.length}/{items.length}</Text></View></View>
  {loading?<View style={s.card}><Text style={s.body}>Menyusun rekomendasi berdasarkan progres...</Text></View>:null}
  {error?<View style={s.card}><Text style={s.error}>{error}</Text></View>:null}
  {!loading&&!error?<><Text style={s.section}>PRIORITAS BERDASARKAN KINERJA</Text>{attempted.length===0?<View style={s.card}><Text style={s.cardTitle}>Belum ada riwayat kompetensi</Text><Text style={s.body}>Mulai dari indikator yang memiliki soal terpetakan. Setelah beberapa latihan, urutan rekomendasi akan mengikuti area dengan skor terendah.</Text></View>:null}
  {attempted.slice(0,8).map((item,index)=><View key={item.id} style={s.card}><View style={s.head}><Text style={s.code}>{item.id}</Text><Text style={[s.score,{color:(item.score??100)<60?C.red:(item.score??100)<80?C.amber:C.mint}]}>{item.score}%</Text></View><Text style={s.cardTitle}>{item.title}</Text><Text style={s.body}>{item.category} · {item.attempts} jawaban tercatat · {item.questionCount} soal tersedia</Text><Text style={s.description}>{item.description}</Text><Pressable disabled={!item.questionCount} onPress={()=>start(item)} style={[s.button,!item.questionCount&&s.disabled]}><Text style={s.buttonText}>Latih kompetensi ini →</Text></Pressable></View>)}
  <Text style={s.section}>AREA BELUM DIKUASAI / BELUM DICOBA</Text>{unattempted.slice(0,10).map(item=><View key={item.id} style={s.compact}><View style={s.head}><Text style={s.code}>{item.id}</Text><Text style={s.status}>{item.questionCount?item.questionCount+" SOAL":"BELUM ADA SOAL"}</Text></View><Text style={s.cardTitle}>{item.title}</Text><Text style={s.body}>{item.category} · {item.questionCount}/{item.targetQuestions} target internal</Text>{item.questionCount?<Pressable onPress={()=>start(item)}><Text style={s.link}>Mulai latihan dasar →</Text></Pressable>:<Text style={s.missing}>Perlu penambahan konten pada bank soal.</Text>}</View>)}
  <Text style={s.footer}>Rekomendasi merupakan heuristik lokal, bukan prediksi kelulusan. Skor tanpa riwayat tidak dianggap sebagai kelemahan; indikator tersebut ditampilkan sebagai materi yang belum diuji.</Text></>:null}
 </ScrollView></SafeAreaView>;
}
const s=StyleSheet.create({safe:{flex:1,backgroundColor:C.bg},page:{padding:18,paddingBottom:36},back:{color:C.cyan,fontSize:11,fontWeight:"800",marginBottom:18},kicker:{color:C.cyan,fontSize:8,fontWeight:"900",letterSpacing:1.4},title:{color:C.ink,fontSize:25,fontWeight:"900",marginTop:7},subtitle:{color:C.muted,fontSize:10,lineHeight:17,marginTop:7},summary:{flexDirection:"row",gap:7,marginTop:14},summaryCell:{flex:1,backgroundColor:"#143448",borderWidth:1,borderColor:"#2D6575",borderRadius:12,padding:10},label:{color:C.muted,fontSize:7,fontWeight:"900"},value:{color:C.ink,fontSize:19,fontWeight:"900",marginTop:6},section:{color:C.ink,fontSize:10,fontWeight:"900",letterSpacing:.7,marginTop:20,marginBottom:9},card:{backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:14,padding:13,marginTop:8},head:{flexDirection:"row",justifyContent:"space-between",alignItems:"center"},code:{color:C.cyan,fontSize:8,fontWeight:"900"},score:{fontSize:13,fontWeight:"900"},cardTitle:{color:C.ink,fontSize:11,fontWeight:"900",marginTop:7},body:{color:C.muted,fontSize:8,lineHeight:14,marginTop:5},description:{color:C.muted,fontSize:8,lineHeight:14,marginTop:7},button:{backgroundColor:"#173A4B",borderWidth:1,borderColor:C.cyan,borderRadius:9,padding:10,alignItems:"center",marginTop:11},buttonText:{color:C.cyan,fontSize:9,fontWeight:"900"},disabled:{opacity:.35},compact:{paddingVertical:10,borderBottomWidth:1,borderBottomColor:C.line},status:{color:C.amber,fontSize:7,fontWeight:"900"},link:{color:C.cyan,fontSize:9,fontWeight:"900",marginTop:8},missing:{color:C.red,fontSize:8,marginTop:7},footer:{color:C.muted,fontSize:8,lineHeight:14,marginTop:15},masteryLink:{backgroundColor:"#142B43",borderWidth:1,borderColor:"#28516A",borderRadius:10,padding:11,marginTop:12},masteryLinkText:{color:C.cyan,fontSize:9,fontWeight:"900"},error:{color:C.red,fontSize:9}});
