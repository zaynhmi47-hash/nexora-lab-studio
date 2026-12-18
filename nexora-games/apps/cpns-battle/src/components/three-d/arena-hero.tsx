import { Pressable, StyleSheet, Text, View } from "react-native";

type Props = { onStart: () => void; onAdaptive: () => void };

export function ArenaHero({ onStart, onAdaptive }: Props) {
  return (
    <View style={s.stage}>
      <View style={s.backPlate} />
      <View style={s.hero}>
        <View style={s.topLine}>
          <View style={s.liveDot} />
          <Text style={s.eyebrow}>NEXORA LEARNING ARENA</Text>
          <Text style={s.season}>SEASON 01</Text>
        </View>
        <Text style={s.title}>Bangun strategi.{"\n"}Menangkan tantangan.</Text>
        <Text style={s.copy}>Persiapkan kompetensi CASN melalui latihan terarah, simulasi CAT, dan evaluasi progres.</Text>
        <View style={s.actions}>
          <Pressable onPress={onStart} style={({ pressed }) => [s.primary, pressed && s.pressed]}>
            <Text style={s.primaryText}>Mulai latihan <Text style={s.arrow}>↗</Text></Text>
          </Pressable>
          <Pressable onPress={onAdaptive} style={({ pressed }) => [s.secondary, pressed && s.pressed]}>
            <Text style={s.secondaryText}>✦  Mode adaptif</Text>
          </Pressable>
        </View>
        <View pointerEvents="none" style={s.art}>
          <View style={s.orbitOuter} />
          <View style={s.orbitInner} />
          <View style={s.coreShadow} />
          <View style={s.core}>
            <View style={s.coreFace} />
            <Text style={s.coreMark}>N</Text>
          </View>
          <View style={s.prismBack} />
          <View style={s.prismFront} />
          <View style={s.sparkOne} />
          <View style={s.sparkTwo} />
        </View>
        <View style={s.footer}>
          <Text style={s.footerLabel}>YOUR PROGRESS</Text>
          <Text style={s.footerValue}>01 <Text style={s.footerSlash}>/</Text> PREPARATION</Text>
        </View>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  stage: { marginBottom: 27, paddingBottom: 5 },
  backPlate: { position: "absolute", left: 10, right: 10, top: 9, bottom: 0, borderRadius: 27, backgroundColor: "#0D2537", transform: [{ perspective: 900 }, { rotateX: "4deg" }] },
  hero: { minHeight: 326, borderRadius: 25, padding: 20, paddingTop: 18, overflow: "hidden", backgroundColor: "#122F45", borderWidth: 1, borderColor: "#326078", transform: [{ perspective: 1100 }, { rotateX: "-2deg" }], shadowColor: "#000", shadowOpacity: 0.32, shadowRadius: 18, shadowOffset: { width: 0, height: 13 }, elevation: 12 },
  topLine: { flexDirection: "row", alignItems: "center", gap: 7, zIndex: 2 },
  liveDot: { width: 6, height: 6, borderRadius: 4, backgroundColor: "#63E2B4", shadowColor: "#63E2B4", shadowOpacity: 0.9, shadowRadius: 7, elevation: 4 },
  eyebrow: { color: "#A6DCE7", fontSize: 8, fontWeight: "900", letterSpacing: 1.25 },
  season: { marginLeft: "auto", color: "#6F9BB0", fontSize: 7, fontWeight: "900", letterSpacing: 1 },
  title: { color: "#F4F8FC", fontSize: 27, lineHeight: 33, fontWeight: "900", marginTop: 22, maxWidth: "83%", zIndex: 2 },
  copy: { color: "#B5C9D9", fontSize: 10, lineHeight: 17, marginTop: 9, maxWidth: "82%", zIndex: 2 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 17, zIndex: 3 },
  primary: { backgroundColor: "#55D6E8", paddingHorizontal: 14, paddingVertical: 11, borderRadius: 10, shadowColor: "#55D6E8", shadowOpacity: 0.22, shadowRadius: 10, shadowOffset: { width: 0, height: 5 }, elevation: 5 },
  primaryText: { color: "#06212B", fontSize: 10, fontWeight: "900" },
  arrow: { fontSize: 13 },
  secondary: { backgroundColor: "rgba(10,28,42,0.55)", borderWidth: 1, borderColor: "#5C9DB0", paddingHorizontal: 12, paddingVertical: 10, borderRadius: 10 },
  secondaryText: { color: "#BDECF1", fontSize: 9, fontWeight: "900" },
  pressed: { opacity: 0.78, transform: [{ translateY: 2 }, { scale: 0.98 }] },
  art: { position: "absolute", width: 168, height: 188, right: -28, top: 61, alignItems: "center", justifyContent: "center", opacity: 0.94 },
  orbitOuter: { position: "absolute", width: 150, height: 150, borderRadius: 80, borderWidth: 1, borderColor: "rgba(113,220,232,0.28)", transform: [{ rotateX: "63deg" }, { rotateZ: "-24deg" }] },
  orbitInner: { position: "absolute", width: 112, height: 112, borderRadius: 60, borderWidth: 1, borderColor: "rgba(113,220,232,0.2)", transform: [{ rotateY: "62deg" }, { rotateZ: "28deg" }] },
  coreShadow: { position: "absolute", width: 83, height: 23, borderRadius: 50, backgroundColor: "#071B2A", bottom: 31, opacity: 0.7, transform: [{ rotateZ: "-18deg" }] },
  core: { width: 76, height: 76, borderRadius: 23, backgroundColor: "#1E7890", borderWidth: 1, borderColor: "#91F1F0", alignItems: "center", justifyContent: "center", transform: [{ perspective: 500 }, { rotateX: "17deg" }, { rotateY: "-24deg" }, { rotateZ: "38deg" }], shadowColor: "#50D6E8", shadowOpacity: 0.5, shadowRadius: 18, shadowOffset: { width: 0, height: 8 }, elevation: 10 },
  coreFace: { position: "absolute", width: 54, height: 54, borderRadius: 16, borderWidth: 1, borderColor: "rgba(210,255,255,0.45)", backgroundColor: "rgba(105,224,230,0.16)" },
  coreMark: { color: "#E8FFFF", fontSize: 25, fontWeight: "900", transform: [{ rotateZ: "-38deg" }], textShadowColor: "#164B61", textShadowRadius: 8 },
  prismBack: { position: "absolute", width: 28, height: 28, borderRadius: 8, right: 26, top: 21, backgroundColor: "rgba(245,198,107,0.78)", borderWidth: 1, borderColor: "#FFE2A0", transform: [{ perspective: 300 }, { rotateX: "48deg" }, { rotateY: "45deg" }, { rotateZ: "32deg" }] },
  prismFront: { position: "absolute", width: 17, height: 17, borderRadius: 5, left: 24, bottom: 31, backgroundColor: "rgba(85,214,165,0.8)", borderWidth: 1, borderColor: "#B3FFE0", transform: [{ rotateX: "45deg" }, { rotateY: "45deg" }, { rotateZ: "20deg" }] },
  sparkOne: { position: "absolute", width: 4, height: 4, borderRadius: 3, backgroundColor: "#F5C66B", right: 26, bottom: 43 },
  sparkTwo: { position: "absolute", width: 3, height: 3, borderRadius: 2, backgroundColor: "#8EEBF0", left: 22, top: 36 },
  footer: { position: "absolute", left: 20, right: 20, bottom: 14, flexDirection: "row", justifyContent: "space-between", zIndex: 2 },
  footerLabel: { color: "#6E9BAF", fontSize: 7, fontWeight: "900", letterSpacing: 1.2 },
  footerValue: { color: "#83B3C4", fontSize: 7, fontWeight: "900", letterSpacing: 1.1 },
  footerSlash: { color: "#4D7288" },
});
