import { Animated, Easing, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { SafeAreaView } from "react-native-safe-area-context";

const C={bg:"#08111F",panel:"#101D2E",line:"#263B52",ink:"#F4F8FC",muted:"#91A4B8",cyan:"#55D6E8",mint:"#55D6A5",amber:"#F5C66B"};
const FEATURES=[
 {n:"01",title:"Navigasi bebas",copy:"Pindah antarsoal dan kembali meninjau jawaban kapan saja.",color:C.cyan},
 {n:"02",title:"Penanda strategis",copy:"Tandai soal yang perlu diperiksa sebelum mengumpulkan ujian.",color:C.amber},
 {n:"03",title:"Sesi tersimpan",copy:"Jawaban dan waktu ujian disimpan otomatis di perangkat.",color:C.mint},
];
function Feature({item}:{item:typeof FEATURES[number]}){return <View style={s.feature}><View style={[s.featureNo,{borderColor:item.color}]}><Text style={[s.featureNoText,{color:item.color}]}>{item.n}</Text></View><View style={{flex:1}}><Text style={s.featureTitle}>{item.title}</Text><Text style={s.featureCopy}>{item.copy}</Text></View><Text style={[s.featureArrow,{color:item.color}]}>↗</Text></View>;}
export default function BattleArenaScreen(){
 const router=useRouter();
 const entrance=useRef(new Animated.Value(0)).current;
 const pulse=useRef(new Animated.Value(1)).current;
 const transition=useRef(new Animated.Value(0)).current;
 const [entering,setEntering]=useState(false);
 useEffect(()=>{
  Animated.timing(entrance,{toValue:1,duration:520,easing:Easing.out(Easing.cubic),useNativeDriver:true}).start();
  const loop=Animated.loop(Animated.sequence([Animated.timing(pulse,{toValue:1.055,duration:1150,easing:Easing.inOut(Easing.sin),useNativeDriver:true}),Animated.timing(pulse,{toValue:1,duration:1150,easing:Easing.inOut(Easing.sin),useNativeDriver:true})]));
  loop.start();return()=>loop.stop();
 },[entrance,pulse]);
 const enterExam=()=>{if(entering)return;setEntering(true);Animated.timing(transition,{toValue:1,duration:240,easing:Easing.out(Easing.cubic),useNativeDriver:true}).start(({finished})=>{if(finished)router.push("/(tabs)/exam");});};
 return <SafeAreaView style={s.safe} edges={["top"]}><ScrollView contentContainerStyle={s.page} showsVerticalScrollIndicator={false}>
  <View style={s.header}><Pressable onPress={()=>router.back()} style={s.back}><Text style={s.backText}>‹</Text></Pressable><View style={{flex:1}}><Text style={s.kicker}>NEXORA GAMES · COMPETITIVE MODE</Text><Text style={s.title}>Battle Arena</Text></View><View style={s.live}><View style={s.liveDot}/><Text style={s.liveText}>READY</Text></View></View>
  <Animated.View style={[s.hero,{opacity:entrance,transform:[{translateY:entrance.interpolate({inputRange:[0,1],outputRange:[18,0]})}]}]}>
   <View style={s.heroGlow}/><Text style={s.heroKicker}>THE EXAMINATION CHAMBER</Text>
   <View style={s.arenaArt}>
    <View style={s.orbitOuter}/><View style={s.orbitInner}/>
    <View style={s.platformBack}/><View style={s.platformMid}/><View style={s.platformFront}/>
    <Animated.View style={[s.core,{transform:[{translateY:-19},{rotateZ:"45deg"},{scale:pulse}]}]}><Text style={s.coreText}>N</Text></Animated.View>
    <View style={s.energyOne}/><View style={s.energyTwo}/>
   </View>
   <Text style={s.heroTitle}>Masuki arena ujian.</Text>
   <Text style={s.heroCopy}>Hadapi simulasi CAT dengan batas waktu, strategi pengerjaan, dan evaluasi hasil dalam satu sesi.</Text>
   <View style={s.heroStats}><View style={s.heroStat}><Text style={s.statValue}>03</Text><Text style={s.statLabel}>KOMPETENSI</Text></View><View style={s.statDivider}/><View style={s.heroStat}><Text style={s.statValue}>01</Text><Text style={s.statLabel}>SESI UJIAN</Text></View><View style={s.statDivider}/><View style={s.heroStat}><Text style={s.statValue}>CAT</Text><Text style={s.statLabel}>SIMULASI</Text></View></View>
  </Animated.View>
  <Animated.View style={{opacity:entrance,transform:[{translateY:entrance.interpolate({inputRange:[0,1],outputRange:[12,0]})}]}}>
  <View style={s.sectionHead}><View><Text style={s.sectionTitle}>Sistem arena</Text><Text style={s.sectionSub}>Mekanisme yang tersedia saat ujian</Text></View></View>
  <View style={s.featureList}>{FEATURES.map(item=><Feature key={item.n} item={item}/>)}</View>
  <View style={s.notice}><Text style={s.noticeMark}>i</Text><Text style={s.noticeText}>Bank soal yang tersedia masih berupa materi contoh internal. Skor dan durasi simulasi bukan ketentuan resmi seleksi CPNS atau prediksi kelulusan.</Text></View>
  <Pressable disabled={entering} onPress={enterExam} style={({pressed})=>[s.start,pressed&&s.startPressed,entering&&{opacity:.7}]}><Text style={s.startTitle}>{entering?"Membuka arena...":"Konfigurasi simulasi CAT"}</Text><Text style={s.startSub}>Pilih mode, jumlah soal, dan durasi ujian  →</Text></Pressable>
  <Pressable onPress={()=>router.push("/learning-world")} style={s.secondary}><Text style={s.secondaryText}>Kembali ke Learning World ↗</Text></Pressable>
  </Animated.View>
  <Animated.View pointerEvents="none" style={[s.transition,{opacity:transition}]}><Text style={s.transitionText}>ENTERING ARENA</Text></Animated.View>
  <Text style={s.footer}>PREPARE · EXECUTE · REVIEW</Text>
 </ScrollView></SafeAreaView>;
}
const s=StyleSheet.create({
 safe:{flex:1,backgroundColor:C.bg},page:{padding:19,paddingTop:12,paddingBottom:34},header:{flexDirection:"row",alignItems:"center",gap:11},back:{width:36,height:36,borderRadius:11,backgroundColor:C.panel,borderWidth:1,borderColor:C.line,alignItems:"center",justifyContent:"center"},backText:{color:C.cyan,fontSize:24,lineHeight:27},kicker:{color:C.cyan,fontSize:7,fontWeight:"900",letterSpacing:1.2},title:{color:C.ink,fontSize:23,fontWeight:"900",marginTop:4},live:{flexDirection:"row",alignItems:"center",gap:6,paddingHorizontal:9,paddingVertical:7,borderWidth:1,borderColor:"#28614A",borderRadius:8,backgroundColor:"#12352D"},liveDot:{width:6,height:6,borderRadius:4,backgroundColor:C.mint},liveText:{color:C.mint,fontSize:7,fontWeight:"900",letterSpacing:1},
 transition:{position:"absolute",left:19,right:19,top:"46%",backgroundColor:"#123448",borderWidth:1,borderColor:"#55D6E8",borderRadius:12,padding:16,alignItems:"center"},transitionText:{color:"#55D6E8",fontSize:10,fontWeight:"900",letterSpacing:2},hero:{backgroundColor:"#0E2031",borderWidth:1,borderColor:"#29475D",borderRadius:22,padding:17,marginTop:20,overflow:"hidden"},heroGlow:{position:"absolute",width:250,height:250,borderRadius:130,backgroundColor:"#16465A",opacity:.38,top:10,alignSelf:"center"},heroKicker:{color:"#7799AE",fontSize:7,fontWeight:"900",letterSpacing:1.3,textAlign:"center"},arenaArt:{height:190,alignItems:"center",justifyContent:"center",marginTop:2},orbitOuter:{position:"absolute",width:190,height:90,borderWidth:1,borderColor:"rgba(85,214,232,.32)",borderRadius:100,transform:[{perspective:500},{rotateX:"64deg"}]},orbitInner:{position:"absolute",width:140,height:65,borderWidth:1,borderColor:"rgba(85,214,232,.18)",borderRadius:100,transform:[{perspective:500},{rotateX:"64deg"}]},platformBack:{position:"absolute",width:116,height:57,borderRadius:20,backgroundColor:"#1B5366",borderWidth:1,borderColor:C.cyan,transform:[{perspective:400},{rotateX:"58deg"},{rotateZ:"45deg"},{translateY:27}]},platformMid:{position:"absolute",width:92,height:45,borderRadius:16,backgroundColor:"#153C51",borderWidth:1,borderColor:"#3D8A9B",transform:[{perspective:400},{rotateX:"58deg"},{rotateZ:"45deg"},{translateY:13}]},platformFront:{position:"absolute",width:70,height:35,borderRadius:13,backgroundColor:"#1A465B",borderWidth:1,borderColor:"#4B9DAD",transform:[{perspective:400},{rotateX:"58deg"},{rotateZ:"45deg"},{translateY:0}]},core:{width:57,height:57,borderRadius:18,backgroundColor:C.cyan,alignItems:"center",justifyContent:"center",borderWidth:4,borderColor:"#A1F1F5",shadowColor:C.cyan,shadowOpacity:.45,shadowRadius:20,shadowOffset:{width:0,height:0},elevation:12,transform:[{translateY:-19},{rotateZ:"45deg"}]},coreText:{color:"#06212B",fontSize:25,fontWeight:"900",transform:[{rotateZ:"-45deg"}]},energyOne:{position:"absolute",width:5,height:5,borderRadius:4,backgroundColor:C.mint,top:35,left:"24%"},energyTwo:{position:"absolute",width:4,height:4,borderRadius:4,backgroundColor:C.amber,bottom:34,right:"23%"},heroTitle:{color:C.ink,fontSize:21,fontWeight:"900",textAlign:"center",marginTop:2},heroCopy:{color:C.muted,fontSize:10,lineHeight:17,textAlign:"center",marginTop:7,paddingHorizontal:6},heroStats:{flexDirection:"row",justifyContent:"space-around",alignItems:"center",borderTopWidth:1,borderTopColor:"#294052",marginTop:18,paddingTop:14},heroStat:{alignItems:"center",flex:1},statValue:{color:C.cyan,fontSize:17,fontWeight:"900"},statLabel:{color:"#7891A5",fontSize:6,fontWeight:"900",letterSpacing:.8,marginTop:4},statDivider:{width:1,height:28,backgroundColor:"#294052"},
 sectionHead:{marginTop:23,marginBottom:11},sectionTitle:{color:C.ink,fontSize:15,fontWeight:"900"},sectionSub:{color:"#71869B",fontSize:8,marginTop:4},featureList:{gap:8},feature:{flexDirection:"row",alignItems:"center",gap:11,backgroundColor:C.panel,borderWidth:1,borderColor:C.line,borderRadius:13,padding:12},featureNo:{width:31,height:31,borderWidth:1,borderRadius:9,alignItems:"center",justifyContent:"center",backgroundColor:"#14283A"},featureNoText:{fontSize:9,fontWeight:"900"},featureTitle:{color:C.ink,fontSize:10,fontWeight:"900"},featureCopy:{color:C.muted,fontSize:8,lineHeight:13,marginTop:4},featureArrow:{fontSize:14,fontWeight:"900"},
 notice:{flexDirection:"row",gap:9,backgroundColor:"#29291F",borderWidth:1,borderColor:"#65502B",borderRadius:11,padding:11,marginTop:13},noticeMark:{width:17,height:17,borderRadius:9,backgroundColor:"#594827",color:C.amber,textAlign:"center",fontSize:11,fontWeight:"900",overflow:"hidden"},noticeText:{flex:1,color:"#D9C99F",fontSize:8,lineHeight:14},start:{backgroundColor:C.cyan,borderRadius:13,padding:15,marginTop:17,alignItems:"center"},startPressed:{opacity:.82,transform:[{translateY:2}]},startTitle:{color:"#06212B",fontSize:12,fontWeight:"900"},startSub:{color:"#12414B",fontSize:8,fontWeight:"700",marginTop:5},secondary:{borderWidth:1,borderColor:C.line,borderRadius:12,padding:13,alignItems:"center",marginTop:9},secondaryText:{color:C.cyan,fontSize:10,fontWeight:"800"},footer:{color:"#61778A",fontSize:7,fontWeight:"900",letterSpacing:1.3,textAlign:"center",marginTop:18}
});