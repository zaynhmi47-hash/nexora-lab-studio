import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { getPracticeSummary, type PracticeSummary } from "@/lib/progress-store";
import { ArenaHero } from "@/components/three-d/arena-hero";

const C = { bg:"#08111F", panel:"#101D2E", panel2:"#14263B", line:"#263B52", ink:"#F4F8FC", muted:"#91A4B8", cyan:"#55D6E8", mint:"#55D6A5" };
const EMPTY: PracticeSummary = { attempts:0, questionsAnswered:0, topScoreAnswers:0, points:0, maxPoints:0, accuracy:0, recentAttempts:[] };

function Metric({label,value,hint,index}:{label:string;value:string;hint:string;index:number}) {
  return <View style={[s.metric,{transform:[{perspective:700},{rotateX:index%2===0?"2deg":"-2deg"},{translateY:index%2===0?0:3}]}]}>
    <View style={s.metricTop}><View style={[s.metricDot,{backgroundColor:index===1?C.mint:C.cyan}]}/><Text style={s.metricLabel}>{label}</Text></View>
    <Text style={s.metricValue}>{value}</Text><Text style={s.metricHint}>{hint}</Text>
  </View>;
}

function QuickLink({label,detail,onPress,accent}:{label:string;detail:string;onPress:()=>void;accent?:boolean}) {
  return <Pressable onPress={onPress} style={({pressed})=>[s.quickLink,accent&&s.quickAccent,pressed&&s.quickPressed]}>
    <View style={[s.quickGlyph,accent&&s.quickGlyphAccent]}><Text style={[s.quickGlyphText,accent&&{color:"#06212B"}]}>{accent?"✦":"◇"}</Text></View>
    <View style={s.quickBody}><Text style={s.quickTitle}>{label}</Text><Text style={s.quickDetail}>{detail}</Text></View>
    <Text style={s.quickArrow}>↗</Text>
  </Pressable>;
}

export default function HomeScreen() {
 const router=useRouter(); const [summary,setSummary]=useState(EMPTY);
 useFocusEffect(useCallback(()=>{let active=true;getPracticeSummary().then(v=>{if(active)setSummary(v);});return()=>{active=false;};},[]));
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page} showsVerticalScrollIndicator={false}>
  <View style={s.top}><View><Text style={s.kicker}>NEXORA GAMES  /  LEARNING ARENA</Text><Text style={s.heading}>CPNS Battle</Text></View><Pressable onPress={()=>router.push("/(tabs)/profile")} style={s.avatar}><Text style={s.avatarText}>U</Text></Pressable></View>
  <ArenaHero onStart={()=>router.push("/(tabs)/practice")} onAdaptive={()=>router.push("/adaptive-practice")}/>
  <Pressable onPress={()=>router.push("/games")} style={{flexDirection:"row",alignItems:"center",gap:12,backgroundColor:"#142F42",borderWidth:1,borderColor:"#326078",borderRadius:15,padding:14,marginTop:13,marginBottom:22}}><View style={{width:40,height:40,borderRadius:12,backgroundColor:"#55D6E8",alignItems:"center",justifyContent:"center"}}><Text style={{color:"#06212B",fontSize:21,fontWeight:"900"}}>♠</Text></View><View style={{flex:1}}><Text style={{color:"#F4F8FC",fontSize:12,fontWeight:"900"}}>Game Hub</Text><Text style={{color:"#91A4B8",fontSize:9,marginTop:4}}>Remi, gaple, kartu, strategi, dan permainan lainnya</Text></View><Text style={{color:"#55D6E8",fontSize:18,fontWeight:"900"}}>↗</Text></Pressable>
  <View style={s.sectionHead}><View><Text style={s.sectionTitle}>Ringkasan belajar</Text><Text style={s.sectionSub}>Statistik dari aktivitas di perangkat ini</Text></View><Text onPress={()=>router.push("/(tabs)/progress")} style={s.action}>Detail ↗</Text></View>
  <View style={s.metrics}>
    <Metric index={0} label="SOAL DIJAWAB" value={String(summary.questionsAnswered)} hint="Total latihan"/>
    <Metric index={1} label="CAPAIAN SKOR" value={summary.questionsAnswered?summary.accuracy+"%":"—"} hint="Poin dibanding maksimum"/>
    <Metric index={2} label="TOTAL POIN" value={String(summary.points)} hint="Poin terkumpul"/>
    <Metric index={3} label="SESI LATIHAN" value={String(summary.attempts)} hint="Sesi tersimpan"/>
  </View>
  <View style={s.sectionHead}><View><Text style={s.sectionTitle}>Ruang belajar</Text><Text style={s.sectionSub}>Pilih jalur persiapan berikutnya</Text></View></View>
  <View style={s.quickGrid}>
    <QuickLink label="Penguasaan kompetensi" detail="Peta kemampuan TWK, TIU, TKP" onPress={()=>router.push("/competency-mastery")}/>
    <QuickLink label="Rencana latihan" detail="Target dan rekomendasi otomatis" onPress={()=>router.push("/study-recommendations")}/>
    <QuickLink label="Jadwal belajar" detail="Atur target dan ritme mingguan" onPress={()=>router.push("/study-plan")}/>
    <QuickLink label="Pengulangan soal" detail="Perkuat materi yang perlu diingat" onPress={()=>router.push("/review-queue")}/>
    <QuickLink label="Level & pencapaian" detail="XP, misi harian, dan lencana" onPress={()=>router.push("/progression")}/>
  </View>
  <Pressable onPress={()=>router.push("/learning-world")} style={s.worldEntry}><View style={s.worldEntryIcon}><Text style={s.worldEntryGlyph}>⌘</Text></View><View style={{flex:1}}><Text style={s.worldEntryTitle}>Jelajahi Learning World</Text><Text style={s.worldEntrySub}>Masuki tiga area kompetensi dalam peta 3D interaktif</Text></View><Text style={s.worldEntryArrow}>↗</Text></Pressable>
  <View style={s.sectionHead}><View><Text style={s.sectionTitle}>Tiga area kompetensi</Text><Text style={s.sectionSub}>Materi inti latihan CASN</Text></View><Text onPress={()=>router.push("/(tabs)/practice")} style={s.action}>Semua soal ↗</Text></View>
  <View style={s.subjects}>
   <Pressable style={[s.subject,{borderLeftColor:"#55D6E8"}]} onPress={()=>router.push("/(tabs)/practice")}><View style={[s.mark,{backgroundColor:"#183C55"}]}><Text style={s.code}>TWK</Text></View><View style={s.subjectBody}><Text style={s.subjectTitle}>Wawasan Kebangsaan</Text><Text style={s.subjectDesc}>Pancasila, UUD 1945, nasionalisme</Text></View><Text style={s.chevron}>↗</Text></Pressable>
   <Pressable style={[s.subject,{borderLeftColor:"#55D6A5"}]} onPress={()=>router.push("/(tabs)/practice")}><View style={[s.mark,{backgroundColor:"#214438"}]}><Text style={s.code}>TIU</Text></View><View style={s.subjectBody}><Text style={s.subjectTitle}>Intelegensia Umum</Text><Text style={s.subjectDesc}>Verbal, numerik, penalaran</Text></View><Text style={s.chevron}>↗</Text></Pressable>
   <Pressable style={[s.subject,{borderLeftColor:"#F5C66B"}]} onPress={()=>router.push("/(tabs)/practice")}><View style={[s.mark,{backgroundColor:"#4A3825"}]}><Text style={s.code}>TKP</Text></View><View style={s.subjectBody}><Text style={s.subjectTitle}>Karakteristik Pribadi</Text><Text style={s.subjectDesc}>Pelayanan, integritas, kerja sama</Text></View><Text style={s.chevron}>↗</Text></Pressable>
  </View>
  <View style={s.catStage}><View style={s.catDepth}/><View style={s.catCard}><View style={s.catHead}><Text style={s.catEyebrow}>SIMULASI UJIAN</Text><View style={s.pill}><Text style={s.pillText}>CAT</Text></View></View><Text style={s.catTitle}>Uji kesiapan dalam arena.</Text><Text style={s.catCopy}>Kerjakan soal dengan timer, tandai soal ragu, dan tinjau hasil setelah ujian selesai.</Text><Pressable onPress={()=>router.push("/battle-arena")} style={s.catButton}><Text style={s.catButtonText}>Masuk simulasi  ↗</Text></Pressable></View></View>
  <Text style={s.foot}>CPNS BATTLE  ·  NEXORA GAMES  ·  EARLY ACCESS</Text><Text style={s.disclaimer}>Bank soal saat ini merupakan materi contoh untuk pengembangan aplikasi, bukan soal resmi atau prediksi kelulusan.</Text>
 </ScrollView></SafeAreaView>;
}

const s=StyleSheet.create({
 safe:{flex:1,backgroundColor:C.bg},page:{paddingHorizontal:19,paddingTop:13,paddingBottom:34},top:{flexDirection:"row",justifyContent:"space-between",alignItems:"center",marginBottom:19},kicker:{color:C.cyan,fontSize:8,fontWeight:"900",letterSpacing:1.5},heading:{color:C.ink,fontSize:25,fontWeight:"900",marginTop:6},avatar:{width:41,height:41,borderRadius:14,backgroundColor:C.panel2,borderWidth:1,borderColor:C.line,alignItems:"center",justifyContent:"center",shadowColor:"#000",shadowOpacity:.2,shadowRadius:8,shadowOffset:{width:0,height:4},elevation:4},avatarText:{color:C.cyan,fontWeight:"900",fontSize:15},
 sectionHead:{flexDirection:"row",alignItems:"center",justifyContent:"space-between",marginBottom:12,marginTop:1},sectionTitle:{color:C.ink,fontSize:15,fontWeight:"900"},sectionSub:{color:"#71869B",fontSize:8,marginTop:4},action:{color:C.cyan,fontSize:9,fontWeight:"900"},metrics:{flexDirection:"row",flexWrap:"wrap",gap:9,marginBottom:25},metric:{width:"48%",flexGrow:1,backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:14,padding:12,shadowColor:"#000",shadowOpacity:.2,shadowRadius:9,shadowOffset:{width:0,height:6},elevation:4},metricTop:{flexDirection:"row",alignItems:"center",gap:6},metricDot:{width:5,height:5,borderRadius:4},metricLabel:{color:C.muted,fontSize:7,fontWeight:"900",letterSpacing:.8},metricValue:{color:C.ink,fontSize:23,fontWeight:"900",marginTop:9},metricHint:{color:"#6F849A",fontSize:8,marginTop:3},
 worldEntry:{flexDirection:"row",alignItems:"center",gap:11,backgroundColor:"#132F42",borderWidth:1,borderColor:"#326078",borderRadius:15,padding:13,marginBottom:22,shadowColor:"#000",shadowOpacity:.2,shadowRadius:9,shadowOffset:{width:0,height:5},elevation:4},worldEntryIcon:{width:37,height:37,borderRadius:11,backgroundColor:"#55D6E8",alignItems:"center",justifyContent:"center"},worldEntryGlyph:{color:"#06212B",fontSize:20,fontWeight:"900"},worldEntryTitle:{color:C.ink,fontSize:10,fontWeight:"900"},worldEntrySub:{color:C.muted,fontSize:8,lineHeight:13,marginTop:4},worldEntryArrow:{color:C.cyan,fontSize:16,fontWeight:"900"},quickGrid:{gap:8,marginBottom:25},quickLink:{flexDirection:"row",alignItems:"center",gap:10,backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:13,padding:11,shadowColor:"#000",shadowOpacity:.14,shadowRadius:7,shadowOffset:{width:0,height:4},elevation:3},quickAccent:{borderColor:"#326078",backgroundColor:"#122B3E"},quickPressed:{transform:[{translateY:2}],opacity:.82},quickGlyph:{width:34,height:34,borderRadius:10,backgroundColor:"#1B3448",alignItems:"center",justifyContent:"center"},quickGlyphAccent:{backgroundColor:C.cyan},quickGlyphText:{color:C.cyan,fontSize:17,fontWeight:"900"},quickBody:{flex:1},quickTitle:{color:C.ink,fontSize:10,fontWeight:"900"},quickDetail:{color:C.muted,fontSize:8,marginTop:4},quickArrow:{color:C.cyan,fontSize:15,fontWeight:"900",paddingHorizontal:4},
 subjects:{gap:8,marginBottom:24},subject:{flexDirection:"row",alignItems:"center",backgroundColor:C.panel,borderWidth:1,borderLeftWidth:3,borderColor:C.line,borderRadius:13,padding:11,shadowColor:"#000",shadowOpacity:.17,shadowRadius:7,shadowOffset:{width:0,height:4},elevation:3},mark:{width:42,height:42,borderRadius:12,alignItems:"center",justifyContent:"center"},code:{color:C.ink,fontSize:10,fontWeight:"900"},subjectBody:{flex:1,marginLeft:11},subjectTitle:{color:C.ink,fontSize:11,fontWeight:"800"},subjectDesc:{color:C.muted,fontSize:8,marginTop:4},chevron:{color:C.cyan,fontSize:17,marginHorizontal:5},
 catStage:{marginTop:2,marginBottom:20,paddingBottom:5},catDepth:{position:"absolute",left:9,right:9,top:8,bottom:0,borderRadius:19,backgroundColor:"#0C2C3D",transform:[{perspective:800},{rotateX:"4deg"}]},catCard:{backgroundColor:C.panel,borderColor:"#326078",borderWidth:1,borderRadius:17,padding:16,shadowColor:"#000",shadowOpacity:.24,shadowRadius:12,shadowOffset:{width:0,height:8},elevation:6},catHead:{flexDirection:"row",justifyContent:"space-between",alignItems:"center"},catEyebrow:{color:C.cyan,fontSize:8,fontWeight:"900",letterSpacing:1.3},pill:{backgroundColor:"#1A3E50",paddingHorizontal:9,paddingVertical:5,borderRadius:6},pillText:{color:C.cyan,fontSize:8,fontWeight:"900"},catTitle:{color:C.ink,fontSize:18,fontWeight:"900",marginTop:13},catCopy:{color:C.muted,fontSize:9,lineHeight:16,marginTop:6},catButton:{alignSelf:"flex-start",borderWidth:1,borderColor:C.cyan,paddingHorizontal:12,paddingVertical:9,borderRadius:9,marginTop:13},catButtonText:{color:C.cyan,fontSize:9,fontWeight:"900"},foot:{color:"#657B90",fontSize:7,fontWeight:"900",letterSpacing:1.2,textAlign:"center",marginTop:10},disclaimer:{color:"#52677C",fontSize:8,lineHeight:14,textAlign:"center",marginTop:6}
});
