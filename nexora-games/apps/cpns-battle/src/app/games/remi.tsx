import { useEffect, useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { GameTableScene } from "@/components/three-d/game-table-scene";
import { chooseRemiBotDiscard, chooseRemiBotDraw, createRemiDeck, findRemiMelds, getRemiDeadwood, scoreRemiRound, validateRemiMeld, type RemiCard, type RemiMeld } from "@nexora/game-core";

type Card = RemiCard;
type Turn = "player" | "bot";
type Phase = "draw" | "discard";
type Status = "playing" | "round-ended";

const deal = () => {
  const cards = createRemiDeck();
  return {
    player: cards.slice(0, 7),
    bot: cards.slice(7, 14),
    deck: cards.slice(14),
  };
};

function rankValue(card: Card) {
  if (card.rank === "A") return 1;
  if (card.rank === "J") return 11;
  if (card.rank === "Q") return 12;
  if (card.rank === "K") return 13;
  return Number(card.rank);
}

function CardFace({
  card,
  selected,
  onPress,
}: {
  card: Card;
  selected: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable onPress={onPress} style={[s.card, selected && s.selected]}>
      <Text style={[s.rank, { color: card.color }]}>{card.rank}</Text>
      <Text style={[s.suit, { color: card.color }]}>{card.suit}</Text>
    </Pressable>
  );
}

export default function RemiScreen() {
  const router = useRouter();
  const initial = useMemo(() => deal(), []);
  const [deck, setDeck] = useState(initial.deck);
  const [hand, setHand] = useState(initial.player);
  const [botHand, setBotHand] = useState(initial.bot);
  const [selected, setSelected] = useState<string[]>([]);
  const [discard, setDiscard] = useState<Card[]>([]);\n  const [tableMelds, setTableMelds] = useState<RemiMeld[]>([]);\n  const [roundResult, setRoundResult] = useState<ReturnType<typeof scoreRemiRound> | null>(null);
  const [turn, setTurn] = useState<Turn>("player");
  const [phase, setPhase] = useState<Phase>("draw");
  const [status, setStatus] = useState<Status>("playing");
  const [message, setMessage] = useState("Giliran Anda. Ambil satu kartu dari tumpukan.");
  const [animationKey, setAnimationKey] = useState(0);
  const [motionAction, setMotionAction] = useState<"deal" | "draw" | "discard" | "opponent-play">("deal");

  const draw = (fromDiscard = false) => {
    if (turn !== "player" || phase !== "draw" || status !== "playing") return;
    if (fromDiscard && discard.length) {\n      const [top, ...remaining] = discard;\n      setMotionAction("draw");\n      setAnimationKey((value) => value + 1);\n      setHand((current) => [...current, top]);\n      setDiscard(remaining);\n      setPhase("discard");\n      setMessage("Kartu teratas dari buangan diambil. Pilih satu kartu untuk dibuang.");\n      return;\n    }\n    if (!deck.length) {
      setStatus("round-ended");
      setMessage("Tumpukan habis. Ronde berakhir; mulai ulang untuk bermain lagi.");
      return;
    }
    setMotionAction("draw");
    setAnimationKey((value) => value + 1);
    setHand((current) => [...current, deck[0]]);
    setDeck((current) => current.slice(1));
    setPhase("discard");
    setMessage("Pilih satu kartu untuk dibuang. Anda dapat memvalidasi kombinasi sebelum membuang.");
  };

  const drop = () => {
    if (turn !== "player" || phase !== "discard" || status !== "playing") return;
    if (selected.length !== 1) {
      setMessage("Pilih tepat satu kartu untuk dibuang.");
      return;
    }
    const card = hand.find((item) => item.id === selected[0]);
    if (!card) return;

    setMotionAction("discard");
    setAnimationKey((value) => value + 1);
    setHand((current) => current.filter((item) => item.id !== card.id));
    setDiscard((current) => [card, ...current]);
    setSelected([]);
    setTurn("bot");
    setPhase("draw");
    setMessage("Kartu dibuang. Bot sedang mengambil dan memilih kartu…");
  };

  const layMeld = () => {\n    if (turn !== "player" || phase !== "discard" || status !== "playing") return;\n    const cards = hand.filter((card) => selected.includes(card.id));\n    const validation = validateRemiMeld(cards);\n    if (!validation.valid) { setMessage(validation.reason); return; }\n    const meld: RemiMeld = { id: cards.map((card) => card.id).sort().join("|"), kind: validation.kind, cards };\n    setTableMelds((current) => [...current, meld]);\n    setHand((current) => current.filter((card) => !selected.includes(card.id)));\n    setSelected([]);\n    if (cards.length === hand.length) {\n      const result = scoreRemiRound([], botHand);\n      setRoundResult(result);\n      setStatus("round-ended");\n      setMessage("Semua kartu Anda berhasil menjadi kombinasi. Ronde selesai; Anda menang.");\n      return;\n    }\n    setMessage(`${validation.kind.toUpperCase()} diletakkan di meja. Buang satu kartu tersisa untuk mengakhiri giliran.`);\n  };\n\n  const validateMeld = () => {
    const cards = hand.filter((card) => selected.includes(card.id));
    const result = validateRemiMeld(cards);
    setMessage(result.valid
      ? `Kombinasi valid: ${result.kind === "set" ? "SET" : "RUN"}.`
      : result.reason);
  };

  useEffect(() => {
    if (turn !== "bot" || status !== "playing") return;

    const timer = setTimeout(() => {
      if (!deck.length) {
        setStatus("round-ended");
        setMessage("Tumpukan habis setelah giliran bot. Ronde berakhir.");
        return;
      }

      setMotionAction("opponent-play");
      setAnimationKey((value) => value + 1);
      const drawn = [...botHand, deck[0]];
      const nextDeck = deck.slice(1);
      const discardIndex = drawn.reduce(
        (bestIndex, card, index, cards) =>
          rankValue(card) > rankValue(cards[bestIndex]) ? index : bestIndex,
        0,
      );
      const discarded = drawn[discardIndex];
      setBotHand(drawn.filter((_, index) => index !== discardIndex));
      setDeck(nextDeck);
      setDiscard((current) => [discarded, ...current]);
      setTurn("player");
      setPhase("draw");
      setMessage("Bot mengambil dan membuang satu kartu. Giliran Anda.");
    }, 700);

    return () => clearTimeout(timer);
  }, [turn, status, botHand, deck, discard, hand]);

  const reset = () => {
    const next = deal();
    setMotionAction("deal");
    setAnimationKey((value) => value + 1);
    setHand(next.player);
    setBotHand(next.bot);
    setDeck(next.deck);
    setDiscard([]);\n    setTableMelds([]);\n    setRoundResult(null);
    setSelected([]);
    setTurn("player");
    setPhase("draw");
    setStatus("playing");
    setMessage("Ronde baru dimulai. Giliran Anda.");
  };

  const statusLabel = status === "round-ended"
    ? "RONDE BERAKHIR"
    : turn === "player"
      ? phase === "draw" ? "GILIRAN ANDA · AMBIL" : "GILIRAN ANDA · BUANG"
      : "GILIRAN BOT";

  return (
    <SafeAreaView style={s.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={s.page}>
        <Pressable onPress={() => router.back()}><Text style={s.back}>‹  GAME HUB</Text></Pressable>
        <Text style={s.kicker}>CARD TABLE / VS BOT</Text>
        <Text style={s.title}>Remi</Text>
        <Text style={s.sub}>Mode latihan · satu lawan satu</Text>
        <View style={s.status}>
          <Text style={s.statusText}>{statusLabel}</Text>
          <Text style={s.deckCount}>DEK {deck.length}</Text>
        </View>
        <View style={{ marginTop: 14 }}>
          <GameTableScene
            mode="cards"
            height={205}
            animationKey={animationKey}
            pieces={hand.map((card) => ({ id: card.id, accent: card.color }))}
            tablePieces={[...tableMelds.flatMap((meld) => meld.cards), ...discard.slice(0, 3)].slice(-9).map((card) => ({ id: card.id, accent: card.color }))}
            opponentCount={botHand.length}
            activeSeat={turn === "player" ? "player" : "opponent"}
            motionAction={motionAction}
            selectedId={selected[0] ?? null}
            onSelect={(id) => {
              if (turn === "player" && phase === "discard" && status === "playing") {
                setSelected([id]);
              }
            }}
          />
        </View>
        <View style={s.table}>
          <Text style={s.tableLabel}>AREA KARTU</Text>
          <View style={s.piles}>
            <Pressable style={s.deck} onPress={draw}>
              <Text style={s.deckMark}>N</Text>
              <Text style={s.deckCount}>{deck.length} kartu</Text>
              <Text style={s.deckHint}>AMBIL</Text>
            </Pressable>
            <View style={s.discard}>
              <Text style={s.discardText}>{discard[0]?.rank ?? "—"}</Text>
              <Text style={[s.discardSuit, { color: discard[0]?.color ?? "#D94A62" }]}>{discard[0]?.suit ?? "♢"}</Text>
              <Text style={s.deckCount}>BUANGAN</Text>
            </View>
          </View>
          <Text style={s.message}>{message}</Text>\n          {discard.length > 0 && <Pressable style={s.takeDiscard} onPress={() => draw(true)}><Text style={s.takeDiscardText}>AMBIL KARTU BUANGAN</Text></Pressable>}
        </View>
        <View style={s.opponent}>
          <View><Text style={s.opponentTitle}>LAWAN BOT</Text><Text style={s.opponentSub}>Kartu tertutup</Text></View>
          <Text style={s.opponentCount}>{botHand.length} kartu</Text>
        </View>
        <View style={s.row}>
          <Text style={s.handTitle}>KARTU ANDA</Text>
          <Text style={s.count}>{hand.length} kartu</Text>
        </View>
        <View style={s.hand}>
          {hand.map((card) => (
            <CardFace
              key={card.id}
              card={card}
              selected={selected.includes(card.id)}
              onPress={() => {
                if (turn !== "player" || phase !== "discard" || status !== "playing") return;
                setSelected((current) => current.includes(card.id)
                  ? current.filter((id) => id !== card.id)
                  : [...current, card.id]);
              }}
            />
          ))}
        </View>
        <View style={s.meldArea}><Text style={s.tableLabel}>KOMBINASI DI MEJA · {tableMelds.length}</Text>{tableMelds.map((meld) => <Text key={meld.id} style={s.meldText}>{meld.kind.toUpperCase()}: {meld.cards.map((card) => card.rank + card.suit).join("  ")}</Text>)}</View>\n        <Text style={s.deadwood}>Deadwood tangan: {getRemiDeadwood(hand)} poin</Text>\n        {roundResult && <Text style={s.message}>Skor ronde — Anda: {roundResult.playerScore} · Bot: {roundResult.botScore}</Text>}\n        <Pressable style={s.primary} onPress={validateMeld} disabled={turn !== "player" || phase !== "discard"}>
          <Text style={s.primaryText}>Validasi kombinasi terpilih</Text>
        </Pressable>
        <Pressable style={s.primary} onPress={layMeld} disabled={turn !== "player" || phase !== "discard"}>\n          <Text style={s.primaryText}>Letakkan SET / RUN ke meja</Text>\n        </Pressable>\n        <Pressable style={s.primary} onPress={drop} disabled={turn !== "player" || phase !== "discard"}>
          <Text style={s.primaryText}>Buang satu kartu terpilih</Text>
        </Pressable>
        <Pressable style={s.secondary} onPress={reset}><Text style={s.secondaryText}>Mulai ulang</Text></Pressable>
        <Text style={s.note}>Giliran dasar sudah berjalan melawan bot: pemain mengambil lalu membuang satu kartu, bot melakukan hal yang sama. Bot saat ini membuang kartu dengan nilai tertinggi; strategi membentuk set/run, mengambil dari tumpukan buangan, dan penentuan pemenang Remi menjadi iterasi lanjutan.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#08111F" },
  page: { padding: 18, paddingBottom: 40 },
  back: { color: "#55D6E8", fontWeight: "900", marginBottom: 18 },
  kicker: { color: "#55D6E8", fontSize: 8, fontWeight: "900", letterSpacing: 1.4 },
  title: { color: "#F4F8FC", fontSize: 28, fontWeight: "900", marginTop: 5 },
  sub: { color: "#91A4B8", fontSize: 11, marginTop: 5 },
  status: { flexDirection: "row", justifyContent: "space-between", backgroundColor: "#14283A", borderRadius: 12, padding: 12, marginTop: 17 },
  statusText: { color: "#55D6E8", fontWeight: "900", fontSize: 9 },
  table: { backgroundColor: "#123B35", borderColor: "#2B6658", borderWidth: 1, borderRadius: 20, padding: 18, marginTop: 16, minHeight: 215 },
  tableLabel: { color: "#9ADBC7", fontSize: 8, fontWeight: "900", letterSpacing: 1 },
  piles: { flexDirection: "row", justifyContent: "center", gap: 35, marginTop: 18 },
  deck: { width: 82, height: 112, borderRadius: 9, backgroundColor: "#183C55", borderWidth: 2, borderColor: "#55D6E8", alignItems: "center", justifyContent: "center" },
  deckMark: { fontSize: 36, color: "#55D6E8", fontWeight: "900" },
  deckCount: { color: "#B7C8D8", fontSize: 9, marginTop: 5 },
  deckHint: { color: "#55D6E8", fontSize: 8, fontWeight: "900", marginTop: 4 },
  discard: { width: 82, height: 112, borderRadius: 9, backgroundColor: "#F4F8FC", alignItems: "center", justifyContent: "center" },
  discardText: { color: "#172333", fontSize: 24, fontWeight: "900" },
  discardSuit: { fontSize: 22 },
  message: { color: "#D0E2DC", fontSize: 10, lineHeight: 16, marginTop: 16, textAlign: "center" },
  opponent: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", backgroundColor: "#14283A", borderRadius: 13, padding: 13, marginTop: 14 },
  opponentTitle: { color: "#F4F8FC", fontSize: 10, fontWeight: "900" },
  opponentSub: { color: "#91A4B8", fontSize: 9, marginTop: 3 },
  opponentCount: { color: "#55D6E8", fontWeight: "900", fontSize: 11 },
  row: { flexDirection: "row", justifyContent: "space-between", marginTop: 23, marginBottom: 12 },
  handTitle: { color: "#F4F8FC", fontSize: 11, fontWeight: "900" },
  count: { color: "#91A4B8", fontSize: 10 },
  hand: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 8 },
  card: { width: 47, height: 70, backgroundColor: "#F4F8FC", borderRadius: 8, padding: 6, justifyContent: "space-between", borderWidth: 2, borderColor: "#D6DFE8" },
  selected: { borderColor: "#55D6E8", transform: [{ translateY: -7 }] },
  rank: { fontSize: 16, fontWeight: "900" },
  suit: { fontSize: 17, alignSelf: "flex-end" },
  primary: { backgroundColor: "#55D6E8", borderRadius: 12, padding: 14, alignItems: "center", marginTop: 12 },
  primaryText: { color: "#06212B", fontWeight: "900", fontSize: 11 },
  secondary: { borderColor: "#31485E", borderWidth: 1, borderRadius: 12, padding: 13, alignItems: "center", marginTop: 9 },
  secondaryText: { color: "#B7C8D8", fontWeight: "800", fontSize: 11 },
  takeDiscard: { marginTop: 12, alignSelf: "center", borderWidth: 1, borderColor: "#9ADBC7", borderRadius: 9, padding: 9 },\n  takeDiscardText: { color: "#D0E2DC", fontSize: 8, fontWeight: "900" },\n  meldArea: { backgroundColor: "#14283A", borderRadius: 12, padding: 12, marginTop: 16, gap: 6 },\n  meldText: { color: "#9ADBC7", fontSize: 10 },\n  deadwood: { color: "#B7C8D8", fontSize: 10, marginTop: 12 },\n  note: { color: "#6F849A", fontSize: 9, lineHeight: 15, marginTop: 17 },
});
