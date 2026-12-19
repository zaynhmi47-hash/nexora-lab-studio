import { useEffect, useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { GameTableScene } from "@/components/three-d/game-table-scene";
import {
  createGapleSet,
  resolveGaplePlacement,
  countGaplePips,
  findGapleMove,
  resolveGapleBlockedWinner,
  type GapleTile,
} from "@nexora/game-core";

type Tile = GapleTile;
type Turn = "player" | "bot";
type GameStatus = "playing" | "player-won" | "bot-won" | "draw";

const deal = () => {
  const tiles = createGapleSet();
  return {
    player: tiles.slice(0, 7),
    bot: tiles.slice(7, 14),
    chain: tiles.slice(14, 15),
    stock: tiles.slice(15),
  };
};

function TileView({
  tile,
  onPress,
  active = false,
}: {
  tile: Tile;
  onPress: () => void;
  active?: boolean;
}) {
  return (
    <Pressable onPress={onPress} style={[s.tile, active && s.active]}>
      <View style={s.half}><Text style={s.pip}>{tile.a}</Text></View>
      <View style={s.split} />
      <View style={s.half}><Text style={s.pip}>{tile.b}</Text></View>
    </Pressable>
  );
}

export default function GapleScreen() {
  const router = useRouter();
  const initial = useMemo(() => deal(), []);
  const [stock, setStock] = useState(initial.stock);
  const [hand, setHand] = useState(initial.player);
  const [botHand, setBotHand] = useState(initial.bot);
  const [chain, setChain] = useState(initial.chain);
  const [selected, setSelected] = useState<string | null>(null);
  const [turn, setTurn] = useState<Turn>("player");
  const [status, setStatus] = useState<GameStatus>("playing");
  const [message, setMessage] = useState("Giliran Anda. Pilih domino yang cocok dengan ujung rantai.");
  const [animationKey, setAnimationKey] = useState(0);
  const [motionAction, setMotionAction] = useState<"deal" | "draw" | "player-play" | "opponent-play" | "turn">("deal");

  const left = chain[0]?.a ?? 0;
  const right = chain[chain.length - 1]?.b ?? 0;
  const playerCanPlay = Boolean(findGapleMove(hand, left, right));
  const botCanPlay = Boolean(findGapleMove(botHand, left, right));

  const play = (tile: Tile, side: "left" | "right") => {
    if (turn !== "player" || status !== "playing") return;
    const result = resolveGaplePlacement(tile, side, left, right);
    if (!result.valid) {
      setMessage(result.reason);
      return;
    }

    setMotionAction("player-play");
    setAnimationKey((value) => value + 1);
    const nextHand = hand.filter((item) => item.id !== tile.id);
    setChain((current) => side === "left" ? [result.tile, ...current] : [...current, result.tile]);
    setHand(nextHand);
    setSelected(null);

    if (nextHand.length === 0) {
      setStatus("player-won");
      setMessage("Anda menang. Semua domino berhasil dipasang.");
      return;
    }

    setTurn("bot");
    setMessage("Domino terpasang. Bot sedang berpikir…");
  };

  useEffect(() => {
    if (turn !== "bot" || status !== "playing") return;

    const timer = setTimeout(() => {
      const move = findGapleMove(botHand, left, right);
      if (move) {
        setMotionAction("opponent-play");
        setAnimationKey((value) => value + 1);
        const nextBotHand = botHand.filter((tile) => tile.id !== move.tile.id);
        setChain((current) => move.side === "left"
          ? [move.oriented, ...current]
          : [...current, move.oriented]);
        setBotHand(nextBotHand);

        if (nextBotHand.length === 0) {
          setStatus("bot-won");
          setMessage("Bot menang. Semua domino bot berhasil dipasang.");
        } else {
          setTurn("player");
          setMessage("Bot memasang domino. Giliran Anda.");
        }
        return;
      }

      if (stock.length > 0) {
        setMotionAction("draw");
        setAnimationKey((value) => value + 1);
        const drawn = stock[0];
        const nextStock = stock.slice(1);
        const nextBotHand = [...botHand, drawn];
        setStock(nextStock);
        const drawnMove = findGapleMove(nextBotHand, left, right);

        if (drawnMove) {
          const remaining = nextBotHand.filter((tile) => tile.id !== drawnMove.tile.id);
          setChain((current) => drawnMove.side === "left"
            ? [drawnMove.oriented, ...current]
            : [...current, drawnMove.oriented]);
          setBotHand(remaining);
          if (remaining.length === 0) {
            setStatus("bot-won");
            setMessage("Bot menang setelah mengambil dan memasang domino.");
          } else {
            setTurn("player");
            setMessage("Bot mengambil satu domino lalu memasangnya. Giliran Anda.");
          }
        } else {
          setBotHand(nextBotHand);
          setTurn("player");
          setMessage("Bot mengambil domino tetapi belum bisa memasang. Giliran Anda.");
        }
        return;
      }

      setTurn("player");
      setMessage("Bot tidak memiliki langkah dan stok habis. Bot melewati giliran.");
    }, 650);

    return () => clearTimeout(timer);
  }, [turn, status, botHand, stock, left, right]);

  const draw = () => {
    if (turn !== "player" || status !== "playing") return;
    if (playerCanPlay) {
      setMessage("Anda masih memiliki domino yang bisa dipasang.");
      return;
    }
    if (!stock.length) {
      setMessage("Stok habis. Gunakan tombol Lewati giliran.");
      return;
    }
    setMotionAction("draw");
    setAnimationKey((value) => value + 1);
    setHand((current) => [...current, stock[0]]);
    setStock((current) => current.slice(1));
    setMessage("Domino diambil. Periksa apakah sekarang bisa dipasang.");
  };

  const pass = () => {
    if (turn !== "player" || status !== "playing") return;
    if (playerCanPlay) {
      setMessage("Anda masih memiliki langkah yang sah; tidak boleh melewati giliran.");
      return;
    }
    if (stock.length > 0) {
      setMessage("Stok masih tersedia. Ambil domino sebelum melewati giliran.");
      return;
    }
    if (!botCanPlay) {
      const winner = resolveGapleBlockedWinner(hand, botHand);
      setStatus(winner === "player" ? "player-won" : winner === "bot" ? "bot-won" : "draw");
      setMessage(winner === "draw"
        ? "Permainan seri. Nilai kedua pemain sama."
        : winner === "player"
          ? "Permainan terkunci. Anda menang dengan nilai sisa lebih rendah."
          : "Permainan terkunci. Bot menang dengan nilai sisa lebih rendah.");
      return;
    }
    setTurn("bot");
    setMessage("Anda melewati giliran. Bot akan bermain.");
  };

  const reset = () => {
    const next = deal();
    setMotionAction("deal");
    setAnimationKey((value) => value + 1);
    setHand(next.player);
    setBotHand(next.bot);
    setChain(next.chain);
    setStock(next.stock);
    setSelected(null);
    setTurn("player");
    setStatus("playing");
    setMessage("Permainan baru dimulai. Giliran Anda.");
  };

  const resultLabel = status === "player-won"
    ? "ANDA MENANG"
    : status === "bot-won"
      ? "BOT MENANG"
      : status === "draw"
        ? "SERI"
        : turn === "player" ? "GILIRAN ANDA" : "GILIRAN BOT";

  return (
    <SafeAreaView style={s.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={s.page}>
        <Pressable onPress={() => router.back()}><Text style={s.back}>‹  GAME HUB</Text></Pressable>
        <Text style={s.kicker}>DOMINO TABLE / VS BOT</Text>
        <Text style={s.title}>Gaple</Text>
        <Text style={s.sub}>Mode latihan · satu lawan satu</Text>
        <View style={s.status}><Text style={s.statusText}>{resultLabel}</Text><Text style={s.stockText}>STOK {stock.length}</Text></View>
        <View style={{ marginTop: 14 }}>
          <GameTableScene
            mode="domino"
            height={205}
            animationKey={animationKey}
            pieces={hand.map((tile) => ({ id: tile.id, values: [tile.a, tile.b] as [number, number] }))}
            tablePieces={chain.map((tile) => ({ id: tile.id, values: [tile.a, tile.b] as [number, number] }))}
            opponentCount={botHand.length}
            activeSeat={turn === "player" ? "player" : "opponent"}
            motionAction={motionAction}
            selectedId={selected}
            onSelect={(id) => {
              if (turn === "player" && status === "playing") setSelected(id);
            }}
          />
        </View>
        <View style={s.table}>
          <Text style={s.label}>RANTAI DOMINO</Text>
          <Text style={s.ends}>Kiri: {left}   ·   Kanan: {right}</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chain}>
            {chain.map((tile) => <TileView key={tile.id} tile={tile} onPress={() => undefined} />)}
          </ScrollView>
          <Text style={s.message}>{message}</Text>
        </View>
        <View style={s.opponent}>
          <View><Text style={s.opponentTitle}>LAWAN BOT</Text><Text style={s.opponentSub}>Domino tersembunyi</Text></View>
          <View style={s.opponentCount}><Text style={s.opponentNumber}>{botHand.length}</Text><Text style={s.opponentSub}>keping</Text></View>
          <Text style={s.opponentPoints}>{countGaplePips(botHand)} poin</Text>
        </View>
        <View style={s.actions}>
          <Pressable style={s.action} onPress={() => {
            const tile = hand.find((item) => item.id === selected);
            if (tile) play(tile, "left");
            else setMessage("Pilih satu domino terlebih dahulu.");
          }}><Text style={s.actionText}>Pasang kiri</Text></Pressable>
          <Pressable style={s.action} onPress={() => {
            const tile = hand.find((item) => item.id === selected);
            if (tile) play(tile, "right");
            else setMessage("Pilih satu domino terlebih dahulu.");
          }}><Text style={s.actionText}>Pasang kanan</Text></Pressable>
        </View>
        <View style={s.row}>
          <Text style={s.handTitle}>DOMINO ANDA</Text>
          <Text style={s.count}>{hand.length} keping · {countGaplePips(hand)} poin</Text>
        </View>
        <View style={s.hand}>
          {hand.map((tile) => (
            <TileView
              key={tile.id}
              tile={tile}
              active={selected === tile.id}
              onPress={() => setSelected(tile.id === selected ? null : tile.id)}
            />
          ))}
        </View>
        <View style={s.actions}>
          <Pressable style={[s.action, s.drawAction]} onPress={draw}><Text style={s.actionText}>Ambil domino</Text></Pressable>
          <Pressable style={[s.action, s.passAction]} onPress={pass}><Text style={s.actionText}>Lewati giliran</Text></Pressable>
        </View>
        <Pressable style={s.secondary} onPress={reset}><Text style={s.secondaryText}>Mulai ulang</Text></Pressable>
        <Text style={s.note}>Bot menggunakan strategi sederhana: memasang domino bernilai tertinggi yang legal, mengambil satu keping jika tidak memiliki langkah, dan melewati giliran ketika stok habis. Pada kondisi terkunci, pemenang ditentukan dari nilai sisa terendah.</Text>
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
  status: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", backgroundColor: "#14283A", borderRadius: 12, padding: 12, marginTop: 17 },
  statusText: { color: "#55D6E8", fontWeight: "900", fontSize: 10 },
  stockText: { color: "#91A4B8", fontWeight: "900", fontSize: 9 },
  table: { backgroundColor: "#123B35", borderColor: "#2B6658", borderWidth: 1, borderRadius: 20, padding: 16, marginTop: 16, minHeight: 170 },
  label: { color: "#9ADBC7", fontSize: 8, fontWeight: "900", letterSpacing: 1 },
  ends: { color: "#D0E2DC", fontSize: 10, marginTop: 10 },
  chain: { gap: 6, paddingVertical: 18, alignItems: "center" },
  tile: { width: 60, height: 36, backgroundColor: "#F4F8FC", borderRadius: 7, flexDirection: "row", alignItems: "center", justifyContent: "space-around", borderWidth: 2, borderColor: "#D6DFE8", marginRight: 5 },
  active: { borderColor: "#55D6E8", transform: [{ translateY: -5 }] },
  half: { flex: 1, alignItems: "center" },
  pip: { fontSize: 15, color: "#172333", fontWeight: "900" },
  split: { width: 1, height: 27, backgroundColor: "#A8B4C1" },
  message: { color: "#D0E2DC", fontSize: 10, lineHeight: 15, textAlign: "center" },
  opponent: { flexDirection: "row", alignItems: "center", backgroundColor: "#14283A", borderRadius: 14, padding: 13, marginTop: 14, gap: 12 },
  opponentTitle: { color: "#F4F8FC", fontSize: 10, fontWeight: "900" },
  opponentSub: { color: "#91A4B8", fontSize: 9, marginTop: 3 },
  opponentCount: { marginLeft: "auto", alignItems: "center" },
  opponentNumber: { color: "#55D6E8", fontSize: 19, fontWeight: "900" },
  opponentPoints: { color: "#B7C8D8", fontSize: 9 },
  actions: { flexDirection: "row", gap: 9, marginTop: 13 },
  action: { flex: 1, backgroundColor: "#18394A", padding: 12, borderRadius: 10, alignItems: "center" },
  actionText: { color: "#55D6E8", fontSize: 10, fontWeight: "900" },
  drawAction: { backgroundColor: "#204B43" },
  passAction: { backgroundColor: "#3B3545" },
  row: { flexDirection: "row", justifyContent: "space-between", marginTop: 22, marginBottom: 12 },
  handTitle: { color: "#F4F8FC", fontSize: 11, fontWeight: "900" },
  count: { color: "#91A4B8", fontSize: 10 },
  hand: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 7 },
  secondary: { borderColor: "#31485E", borderWidth: 1, borderRadius: 12, padding: 13, alignItems: "center", marginTop: 13 },
  secondaryText: { color: "#B7C8D8", fontWeight: "800", fontSize: 11 },
  note: { color: "#6F849A", fontSize: 9, lineHeight: 15, marginTop: 17 },
});
