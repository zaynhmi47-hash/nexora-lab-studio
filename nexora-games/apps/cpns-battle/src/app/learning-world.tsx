import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import type { ExamCategory } from "@/data/questions";

const C={bg:"#08111F",panel:"#101D2E",line:"#263B52",ink:"#F4F8FC",muted:"#91A4B8",cyan:"#55D6E8",mint:"#55D6A5",amber:"#F5C66B"};
type Area={id:ExamCategory;name:string;short:string;desc:string;topics:string[];color:string;deep:string;symbol:string;level:string};
const AREAS:Area[]=[
{id:"TWK",name:"Benteng Kebangsaan",short:"TWK",desc:"Jelajahi fondasi bernegara, konstitusi, dan identitas kebangsaan.",topics:["Pancasila","UUD 1945","NKRI & Bhinneka Tunggal Ika","Nasionalisme dan HAM"],color:C.cyan,deep:"#16485C",symbol:"✧",level:"AREA 01"},
{id:"TIU",name:"Menara Nalar",short:"TIU",desc:"Asah kemampuan verbal, numerik, dan penalaran secara sistematis.",topics:["Kemampuan verbal","Numerik & aritmetika","Pola dan analogi","Logika dan silogisme"],color:C.mint,deep:"#17483A",symbol:"⌁",level:"AREA 02"},
{id:"TKP",name:"Kawasan Integritas",short:"TKP",desc:"Latih pengambilan keputusan, pelayanan publik, dan perilaku kerja.",topics:["Pelayanan publik","Integritas","Kerja sama","Adaptasi dan prioritas"],color:C.amber,deep:"#594426",symbol:"◇",level:"AREA 03"}
];
function Island({area,selected,onPress,index}:{area:Area;selected:boolean;onPress:()=>void;index:number}){
 return <Pressable accessibilityRole="button" accessibilityState={{selected}} accessibilityLabel={area.name+" "+(selected?"dipilih":"pilih area")} onPress={onPress} style={[s.islandWrap,{transform:[{perspective:850},{rotateX:"8deg"},{translateY:selected?-5:0}]}]}>
  <View style={[s.islandShadow,{backgroundColor:area.deep}]}/>
  <View style={[s.islandTop,{borderColor:selected?area.color:"#34536A",backgroundColor:selected?"#18364A":"#13283B"}]}>
   <View style={[s.islandHalo,{borderColor:area.color}]}/>
   <View style={[s.rockBack,{backgroundColor:area.deep,borderColor:area.color}]}/>
   <View style={[s.rockMid,{backgroundColor:area.deep,borderColor:area.color}]}/>
   <View style={[s.rockFront,{backgroundColor:area.deep,borderColor:area.color}]}/>
   <View style={[s.node,{backgroundColor:area.color,shadowColor:area.color}]}><Text style={s.nodeSymbol}>{area.symbol}</Text></View>
   <View style={s.islandCaption}><Text style={[s.islandCode,{color:area.color}]}>{area.short}</Text><Text style={s.islandName}>{area.name}</Text><Text style={s.islandLevel}>{area.level}</Text></View>
   {selected?<View style={[s.selectedTag,{backgroundColor:area.color}]}><Text style={s.selectedTagText}>DIPILIH</Text></View>:null}
  </View>
 </Pressable>;
}
export default function LearningWorldScreen(){
 const router=useRouter();const [selectedId,setSelectedId]=useState<ExamCategory>("TWK");
 const selected=AREAS.find(a=>a.id===selectedId)??AREAS[0];
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page} showsVerticalScrollIndicator={false}>
  <View style={s.header}><Pressable onPress={()=>router.back()} style={s.back}><Text style={s.backText}>‹</Text></Pressable><View style={{flex:1}}><Text style={s.kicker}>NEXORA GAMES · WORLD MAP</Text><Text style={s.title}>Learning World</Text></View><View style={s.worldBadge}><Text style={s.worldBadgeText}>3D</Text></View></View>
  <View style={s.intro}><Text style={s.introTitle}>Pilih wilayah kompetensimu.</Text><Text style={s.introCopy}>Setiap pulau mewakili jalur pembelajaran. Ketuk pulau untuk melihat materi dan memulai latihan.</Text></View>
  <View style={s.mapStage}>
   <View style={s.mapGlow}/><View style={s.mapGrid}/>
   <View style={s.mapTop}><Text style={s.mapLabel}>THE COMPETENCY ARCHIPELAGO</Text><Text style={s.mapCount}>03 ZONES</Text></View>
   <View style={s.islandGrid}>
    <Island area={AREAS[0]} selected={selectedId==="TWK"} onPress={()=>setSelectedId("TWK")} index={0}/>
    <Island area={AREAS[1]} selected={selectedId==="TIU"} onPress={()=>setSelectedId("TIU")} index={1}/>
    <Island area={AREAS[2]} selected={selectedId==="TKP"} onPress={()=>setSelectedId("TKP")} index={2}/>
   </View>
   <View style={s.mapLegend}><View style={s.legendDot}/><Text style={s.legendText}>KETUK PULAU UNTUK MENJELAJAH</Text></View>
  </View>
  <View style={s.detailHead}><View><Text style={s.detailKicker}>AREA TERPILIH · {selected.short}</Text><Text style={s.detailTitle}>{selected.name}</Text></View><View style={[s.detailSymbol,{backgroundColor:selected.deep,borderColor:selected.color}]}><Text style={[s.detailSymbolText,{color:selected.color}]}>{selected.symbol}</Text></View></View>
  <Text style={s.detailCopy}>{selected.desc}</Text>
  <View style={s.topicCard}><Text style={s.topicHeading}>MATERI YANG DAPAT DIJELAJAHI</Text>{selected.topics.map((topic,i)=><View key={topic} style={s.topicRow}><View style={[s.topicNumber,{backgroundColor:selected.deep}]}><Text style={[s.topicNumberText,{color:selected.color}]}>{String(i+1).padStart(2,"0")}</Text></View><Text style={s.topicText}>{topic}</Text><Text style={s.topicArrow}>↗</Text></View>)}</View>
  <View style={s.info}><Text style={s.infoMark}>i</Text><Text style={s.infoText}>Area ini menggunakan bank soal aktif di perangkat. Materi dan cakupan akan bertambah seiring pengembangan bank soal.</Text></View>
  <Pressable onPress={()=>router.push({pathname:"/(tabs)/practice",params:{category:selected.id}})} style={({pressed})=>[s.startButton,pressed&&{opacity:.8,transform:[{translateY:2}]}]}><Text style={s.startText}>Masuk area {selected.short} <Text style={s.startArrow}>↗</Text></Text></Pressable>
  <Text style={s.footer}>EXPLORE · PRACTICE · IMPROVE</Text>
 </ScrollView></SafeAreaView>;
}
const s=StyleSheet.create({
safe:{flex:1,backgroundColor:C.bg},page:{padding:19,paddingTop:12,paddingBottom:34},header:{flexDirection:"row",alignItems:"center",gap:11},back:{width:36,height:36,borderRadius:11,backgroundColor:C.panel,borderWidth:1,borderColor:C.line,alignItems:"center",justifyContent:"center"},backText:{color:C.cyan,fontSize:24,lineHeight:27},kicker:{color:C.cyan,fontSize:7,fontWeight:"900",letterSpacing:1.25},title:{color:C.ink,fontSize:23,fontWeight:"900",marginTop:4},worldBadge:{width:36,height:36,borderRadius:12,backgroundColor:"#16364B",borderWidth:1,borderColor:"#326078",alignItems:"center",justifyContent:"center"},worldBadgeText:{color:C.cyan,fontSize:11,fontWeight:"900"},
intro:{marginTop:22,marginBottom:16},introTitle:{color:C.ink,fontSize:17,fontWeight:"900"},introCopy:{color:C.muted,fontSize:10,lineHeight:17,marginTop:6},
mapStage:{minHeight:385,borderRadius:22,backgroundColor:"#0D1D2D",borderWidth:1,borderColor:"#263F55",padding:14,overflow:"hidden",shadowColor:"#000",shadowOpacity:.3,shadowRadius:15,shadowOffset:{width:0,height:9},elevation:7},mapGlow:{position:"absolute",width:260,height:260,borderRadius:140,backgroundColor:"#163C50",opacity:.35,top:65,alignSelf:"center"},mapGrid:{position:"absolute",left:-30,right:-30,top:120,height:220,borderTopWidth:1,borderBottomWidth:1,borderColor:"rgba(85,214,232,0.07)",transform:[{perspective:500},{rotateX:"60deg"}]},mapTop:{flexDirection:"row",justifyContent:"space-between",alignItems:"center"},mapLabel:{color:"#7997AB",fontSize:7,fontWeight:"900",letterSpacing:1},mapCount:{color:C.cyan,fontSize:7,fontWeight:"900",letterSpacing:1},islandGrid:{flex:1,justifyContent:"center",gap:12,paddingTop:18,paddingBottom:12},islandWrap:{height:91,marginHorizontal:5},islandShadow:{position:"absolute",left:8,right:8,top:12,bottom:-3,borderRadius:19,transform:[{skewX:"-12deg"},{scaleY:.9}],opacity:.65},islandTop:{flex:1,borderWidth:1,borderRadius:17,flexDirection:"row",alignItems:"center",paddingHorizontal:14,overflow:"hidden",shadowColor:"#000",shadowOpacity:.2,shadowRadius:8,shadowOffset:{width:0,height:5},elevation:5},islandHalo:{position:"absolute",width:88,height:88,borderRadius:50,borderWidth:1,right:3,opacity:.3,transform:[{rotateX:"60deg"}]},rockBack:{position:"absolute",width:46,height:36,right:22,top:5,borderWidth:1,borderRadius:9,opacity:.7,transform:[{perspective:300},{rotateX:"50deg"},{rotateY:"35deg"},{rotateZ:"40deg"}]},rockMid:{position:"absolute",width:34,height:28,right:29,top:12,borderWidth:1,borderRadius:8,transform:[{perspective:300},{rotateX:"50deg"},{rotateY:"35deg"},{rotateZ:"40deg"}]},rockFront:{position:"absolute",width:23,height:20,right:35,top:17,borderWidth:1,borderRadius:6,transform:[{perspective:300},{rotateX:"50deg"},{rotateY:"35deg"},{rotateZ:"40deg"}]},node:{width:37,height:37,borderRadius:12,alignItems:"center",justifyContent:"center",shadowOpacity:.38,shadowRadius:11,shadowOffset:{width:0,height:4},elevation:6},nodeSymbol:{color:"#09202A",fontSize:22,fontWeight:"900"},islandCaption:{marginLeft:12,flex:1},islandCode:{fontSize:8,fontWeight:"900",letterSpacing:1.1},islandName:{color:C.ink,fontSize:11,fontWeight:"900",marginTop:4},islandLevel:{color:"#7993A8",fontSize:6,fontWeight:"900",letterSpacing:1,marginTop:4},selectedTag:{position:"absolute",right:10,top:9,paddingHorizontal:6,paddingVertical:4,borderRadius:5},selectedTagText:{color:"#09202A",fontSize:6,fontWeight:"900",letterSpacing:.6},mapLegend:{flexDirection:"row",alignItems:"center",justifyContent:"center",gap:7,marginTop:5},legendDot:{width:5,height:5,borderRadius:4,backgroundColor:C.mint},legendText:{color:"#718A9E",fontSize:6,fontWeight:"900",letterSpacing:1},
detailHead:{flexDirection:"row",alignItems:"center",justifyContent:"space-between",marginTop:23},detailKicker:{color:C.cyan,fontSize:7,fontWeight:"900",letterSpacing:1.1},detailTitle:{color:C.ink,fontSize:19,fontWeight:"900",marginTop:5},detailSymbol:{width:43,height:43,borderWidth:1,borderRadius:13,alignItems:"center",justifyContent:"center"},detailSymbolText:{fontSize:22,fontWeight:"900"},detailCopy:{color:C.muted,fontSize:10,lineHeight:17,marginTop:8},topicCard:{backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:15,padding:13,marginTop:16},topicHeading:{color:"#8299AC",fontSize:7,fontWeight:"900",letterSpacing:1},topicRow:{flexDirection:"row",alignItems:"center",gap:10,paddingVertical:10,borderBottomWidth:1,borderBottomColor:"#203349"},topicNumber:{width:27,height:27,borderRadius:8,alignItems:"center",justifyContent:"center"},topicNumberText:{fontSize:8,fontWeight:"900"},topicText:{flex:1,color:"#D9E4ED",fontSize:10,fontWeight:"700"},topicArrow:{color:C.cyan,fontSize:12},info:{flexDirection:"row",gap:9,backgroundColor:"#142B3C",borderWidth:1,borderColor:"#24465B",borderRadius:11,padding:11,marginTop:13},infoMark:{width:17,height:17,borderRadius:9,backgroundColor:"#24516A",color:C.cyan,textAlign:"center",fontSize:11,fontWeight:"900",overflow:"hidden"},infoText:{flex:1,color:"#9CB2C2",fontSize:8,lineHeight:14},startButton:{backgroundColor:C.cyan,borderRadius:12,padding:15,alignItems:"center",marginTop:17,shadowColor:C.cyan,shadowOpacity:.2,shadowRadius:9,shadowOffset:{width:0,height:4},elevation:4},startText:{color:"#06212B",fontSize:11,fontWeight:"900"},startArrow:{fontSize:14},footer:{color:"#61778A",fontSize:7,fontWeight:"900",letterSpacing:1.3,textAlign:"center",marginTop:18}
});
