import {useCallback,useState} from "react";
import {useFocusEffect,useRouter} from "expo-router";
import {Pressable,ScrollView,StyleSheet,Text,View} from "react-native";
import {SafeAreaView} from "react-native-safe-area-context";
import {getPracticeAttempts,type PracticeAttempt,type QuestionReviewSnapshot} from "@/lib/progress-store";
const C={bg:"#08111F",panel:"#101D2E",line:"#263B52",ink:"#F4F8FC",muted:"#91A4B8",cyan:"#55D6E8",mint:"#55D6A5",amber:"#F5C66B",red:"#F28C8C"};
export default function ExamHistoryScreen(){
 const router=useRouter();const[attempts,setAttempts]=useState<PracticeAttempt[]>([]);const[loading,setLoading]=useState(true);const[error,setError]=useState("");
 const refresh=useCallback(()=>{let active=true;setLoading(true);setError("");getPracticeAttempts().then(items=>{if(active)setAttempts(items);}).catch(()=>{if(active)setError("Riwayat CAT tidak dapat dibaca dari penyimpanan perangkat.");}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[]);
 useFocusEffect(refresh);
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page}>
  <Pressable onPress={()=>router.back()}><Text style={s.back}>‹ Kembali ke progres</Text></Pressable>
  <Text style={s.kicker}>CAT SESSION ARCHIVE</Text><Text style={s.title}>Riwayat CAT</Text><Text style={s.subtitle}>Rekaman hasil dan tinjauan jawaban yang disimpan saat sesi dikumpulkan.</Text>
  {loading?<Text style={s.muted}>Memuat riwayat...</Text>:null}{error?<Text style={s.error}>{error}</Text>:null}
  {!loading&&!attempts.length?<View style={s.card}><Text style={s.cardTitle}>Belum ada sesi tersimpan</Text><Text style={s.muted}>Selesaikan simulasi CAT untuk melihat hasilnya di sini.</Text></View>:null}
  {attempts.map((attempt,i)=><View key={attempt.id} style={s.session}>
   <View style={s.sessionHead}><View style={{flex:1}}><Text style={s.kicker}>SESI {attempts.length-i} · {attempt.category}</Text><Text style={s.date}>{new Date(attempt.completedAt).toLocaleString("id-ID",{dateStyle:"medium",timeStyle:"short"})}</Text></View><Text style={s.score}>{attempt.maxPoints?Math.round(attempt.points/attempt.maxPoints*100):0}%</Text></View>
   <Text style={s.total}>{attempt.points} / {attempt.maxPoints} poin</Text><Text style={s.muted}>{attempt.totalQuestions} soal · {attempt.topScoreAnswers} jawaban skor maksimum</Text>
   {attempt.reviewSnapshot?.length?<>
    <Text style={s.section}>Tinjauan jawaban ({attempt.reviewSnapshot.length})</Text>
    {attempt.reviewSnapshot.map((q,index)=><Review key={q.questionId+"-"+index} item={q} index={index}/>)}
   </>:<Text style={s.legacy}>Detail jawaban tidak tersedia untuk sesi lama ini. Ringkasan skor tetap dipertahankan.</Text>}
  </View>)}
 </ScrollView></SafeAreaView>;
}
function Review({item,index}:{item:QuestionReviewSnapshot;index:number}){
 const[expanded,setExpanded]=useState(false);const exact=item.selectedScore===item.maxScore;
 return <View style={s.review}>
  <Pressable onPress={()=>setExpanded(v=>!v)} style={s.reviewToggle}>
   <View style={{flex:1}}><Text style={s.questionNo}>SOAL {index+1} · {item.category} · {item.topic}</Text><Text style={s.prompt} numberOfLines={expanded?undefined:3}>{item.prompt}</Text></View>
   <Text style={[s.points,{color:exact?C.mint:item.selectedOptionId?C.amber:C.red}]}>{item.selectedScore}/{item.maxScore} poin</Text>
  </Pressable>
  <Text style={s.answer}>{item.selectedOptionId?("Jawaban Anda: "+item.selectedOptionId+". "+item.selectedOptionText):"Tidak dijawab"}</Text>
  {expanded?<><Text style={s.bestLabel}>JAWABAN DENGAN SKOR TERTINGGI</Text>{item.bestOptionIds.map((id,i)=><Text key={id} style={s.best}>{id}. {item.bestOptionTexts[i]}</Text>)}<Text style={s.explanation}>{item.explanation}</Text></>:<Pressable onPress={()=>setExpanded(true)}><Text style={s.expand}>Buka pembahasan dan jawaban terbaik ↓</Text></Pressable>}
 </View>;
}
const s=StyleSheet.create({safe:{flex:1,backgroundColor:C.bg},page:{padding:18,paddingBottom:40},back:{color:C.cyan,fontSize:11,fontWeight:"800",marginBottom:22},kicker:{color:C.cyan,fontSize:8,fontWeight:"900",letterSpacing:1.3},title:{color:C.ink,fontSize:27,fontWeight:"900",marginTop:8},subtitle:{color:C.muted,fontSize:11,lineHeight:18,marginTop:8,marginBottom:18},session:{backgroundColor:C.panel,borderColor:C.line,borderWidth:1,borderRadius:15,padding:14,marginBottom:13},sessionHead:{flexDirection:"row",alignItems:"center"},date:{color:C.muted,fontSize:9,marginTop:5},score:{color:C.mint,fontSize:22,fontWeight:"900"},total:{color:C.ink,fontSize:17,fontWeight:"900",marginTop:10},muted:{color:C.muted,fontSize:10,lineHeight:17,marginTop:5},section:{color:C.ink,fontSize:12,fontWeight:"900",marginTop:17,marginBottom:9},review:{backgroundColor:"#0B1726",borderColor:C.line,borderWidth:1,borderRadius:11,padding:11,marginTop:8},reviewToggle:{flexDirection:"row",alignItems:"flex-start",gap:8},questionNo:{color:C.cyan,fontSize:7,fontWeight:"900",letterSpacing:.7},prompt:{color:C.ink,fontSize:10,fontWeight:"800",lineHeight:16,marginTop:6},points:{fontSize:9,fontWeight:"900"},answer:{color:C.muted,fontSize:9,lineHeight:15,marginTop:8},bestLabel:{color:C.amber,fontSize:7,fontWeight:"900",letterSpacing:.8,marginTop:12},best:{color:C.mint,fontSize:9,lineHeight:15,marginTop:5},explanation:{color:"#B7C8D7",fontSize:9,lineHeight:16,marginTop:10},expand:{color:C.cyan,fontSize:9,fontWeight:"800",marginTop:9},legacy:{color:C.muted,fontSize:9,lineHeight:15,marginTop:14},card:{backgroundColor:C.panel,borderColor:C.line,borderWidth:1,borderRadius:14,padding:15},cardTitle:{color:C.ink,fontSize:12,fontWeight:"900"},error:{color:C.red,fontSize:10,marginTop:8}});
