import { useEffect, useMemo, useRef, useState } from "react";
import { AppState, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Haptics from "expo-haptics";
import { loadGameSession, saveGameSession } from "@/lib/game-session-storage";
import {
  createGapleSet,
  resolveGaplePlacement,
  countGaplePips,
  findGapleMoves,
  chooseGapleBotMove,
  drawGapleUntilPlayable,
  selectGapleOpening,
  scoreGapleRound,
  canGaplePass,
  type GapleTile,
  type GapleRoundResult,
} from "@nexora/game-core";

type Tile = GapleTile;
type Turn = "player" | "bot";
type GameStatus = "playing" | "player-won" | "bot-won" | "draw";
type GapleSession = {
  stock: Tile[];
  hand: Tile[];
  botHand: Tile[];
  chain: Tile[];
  selected: string | null;
  turn: Turn;
  roundResult: GapleRoundResult | null;
  status: GameStatus;
  message: string;
  animationKey: number;
  motionAction: "deal" | "draw" | "player-play" | "opponent-play" | "turn";
};
const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isGapleTile = (value: unknown): value is Tile => {
  if (!isRecord(value) || !Number.isInteger(value.a) || !Number.isInteger(value.b) ||
      (value.a as number) < 0 || (value.a as number) > 6 ||
      (value.b as number) < 0 || (value.b as number) > 6 ||
      typeof value.id !== "string") return false;
  return value.id === `${Math.min(value.a as number, value.b as number)}-${Math.max(value.a as number, value.b as number)}`;
};

const isGapleSession = (value: unknown): value is GapleSession => {
  if (!isRecord(value) || !Array.isArray(value.stock) || !Array.isArray(value.hand) ||
      !Array.isArray(value.botHand) || !Array.isArray(value.chain)) return false;
  const allTiles = [...value.stock, ...value.hand, ...value.botHand, ...value.chain];
  if (!allTiles.every(isGapleTile)) return false;
  const ids = allTiles.map((tile: Tile) => tile.id);
  if (ids.length !== 28 || new Set(ids).size !== 28 || value.chain.length < 1) return false;
  if (value.selected !== null &&
      (typeof value.selected !== "string" || !value.hand.some((tile: Tile) => tile.id === value.selected))) return false;
  if (!Number.isInteger(value.animationKey) || (value.animationKey as number) < 0) return false;
  if (value.roundResult !== null && (!isRecord(value.roundResult) ||
      !["player", "bot", "draw"].includes(String(value.roundResult.winner)) ||
      !["empty-hand", "blocked"].includes(String(value.roundResult.reason)) ||
      ![value.roundResult.playerPips, value.roundResult.botPips, value.roundResult.pointsAwarded].every(Number.isFinite))) return false;
  return (value.turn === "player" || value.turn === "bot") &&
    ["playing", "player-won", "bot-won", "draw"].includes(String(value.status)) &&
    (value.status === "playing") === (value.roundResult === null) &&
    typeof value.message === "string" &&
    ["deal", "draw", "player-play", "opponent-play", "turn"].includes(String(value.motionAction));
};

const deal = () => {
  const tiles = createGapleSet();
  const opening = selectGapleOpening(tiles.slice(0, 7), tiles.slice(7, 14));
  return {
    player: opening.playerHand,
    bot: opening.botHand,
    chain: [opening.tile],
    stock: tiles.slice(14),
    turn: opening.firstTurn,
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
    <Pressable accessibilityRole="button" accessibilityLabel={`Domino ${tile.a} dan ${tile.b}${active ? ", dipilih" : ""}`} accessibilityState={{ selected: active }} onPress={onPress} style={[s.tile, active && s.active]}>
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
  const [turn, setTurn] = useState<Turn>(initial.turn);
  const [roundResult, setRoundResult] = useState<GapleRoundResult | null>(null);
  const [status, setStatus] = useState<GameStatus>("playing");
  const [message, setMessage] = useState(initial.turn === "player"
    ? "Giliran Anda. Pilih domino yang cocok dengan ujung rantai."
    : "Bot memegang domino pembuka. Bot memulai permainan.");
  const [animationKey, setAnimationKey] = useState(0);
  const [motionAction, setMotionAction] = useState<"deal" | "draw" | "player-play" | "opponent-play" | "turn">("deal");
  const [hydrated, setHydrated] = useState(false);
  const [appIsActive, setAppIsActive] = useState(AppState.currentState !== "background" && AppState.currentState !== "inactive");
  const [saveFailed, setSaveFailed] = useState(false);
  const [restoreNotice, setRestoreNotice] = useState<"restored" | "invalid" | "unavailable" | "missing">("missing");
  const sessionRef = useRef<GapleSession | null>(null);
  const lastActionAt = useRef(0);

  const session: GapleSession = {
    stock, hand, botHand, chain, selected, turn, roundResult, status,
    message, animationKey, motionAction,
  };
  sessionRef.current = session;

  useEffect(() => {
    let active = true;
    void loadGameSession("gaple", isGapleSession).then((saved) => {
      if (!active) return;
      setRestoreNotice(saved.status);
      if (saved.status === "restored") {
        const state = saved.state;
        setStock(state.stock);
        setHand(state.hand);
        setBotHand(state.botHand);
        setChain(state.chain);
        setSelected(state.selected);
        setTurn(state.turn);
        setRoundResult(state.roundResult);
        setStatus(state.status);
        setMessage(state.message);
        setAnimationKey(state.animationKey);
        setMotionAction(state.motionAction);
      }
      setHydrated(true);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    let active = true;
    void saveGameSession("gaple", session).then(() => {
      if (active) setSaveFailed(false);
    }).catch(() => {
      if (active) setSaveFailed(true);
    });
    return () => { active = false; };
  }, [hydrated, stock, hand, botHand, chain, selected, turn, roundResult, status, message, animationKey, motionAction]);

  useEffect(() => {
    if (!hydrated) return;
    const subscription = AppState.addEventListener("change", (state) => {
      if ((state === "background" || state === "inactive") && sessionRef.current) {
        void saveGameSession("gaple", sessionRef.current).catch(() => undefined);
      }
    });
    return () => subscription.remove();
  }, [hydrated]);
  useEffect(() => {
    const subscription = AppState.addEventListener("change", (state) => {
      setAppIsActive(state === "active");
    });
    return () => subscription.remove();
  }, []);

  const claimAction = () => {
    const now = Date.now();
    if (!hydrated || now - lastActionAt.current < 220) return false;
    lastActionAt.current = now;
    return true;
  };
  const selectionFeedback = () => { void Haptics.selectionAsync().catch(() => undefined); };
  const successFeedback = () => { void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => undefined); };

  const left = chain[0]?.a ?? 0;
  const right = chain[chain.length - 1]?.b ?? 0;
  const playerCanPlay = findGapleMoves(hand, left, right).length > 0;
  const botCanPlay = findGapleMoves(botHand, left, right).length > 0;

  const play = (tile: Tile, side: "left" | "right") => {
    if (turn !== "player" || status !== "playing" || !claimAction()) return;
    const result = resolveGaplePlacement(tile, side, left, right);
    if (!result.valid) {
      setMessage(result.reason);
      return;
    }

    successFeedback();
    setMotionAction("player-play");
    setAnimationKey((value) => value + 1);
    const nextHand = hand.filter((item) => item.id !== tile.id);
    setChain((current) => side === "left" ? [result.tile, ...current] : [...current, result.tile]);
    setHand(nextHand);
    setSelected(null);

    if (nextHand.length === 0) {
      const result = scoreGapleRound([], botHand, "empty-hand", "player");
      setRoundResult(result);
      setStatus("player-won");
      setMessage(`Anda menang. Semua domino terpasang dan memperoleh ${result.pointsAwarded} poin.`);
      return;
    }

    setTurn("bot");
    setMessage("Domino terpasang. Bot sedang berpikir…");
  };

  useEffect(() => {
    if (!hydrated || !appIsActive || turn !== "bot" || status !== "playing") return;

    const timer = setTimeout(() => {
      const move = chooseGapleBotMove(botHand, left, right);
      if (move) {
        setMotionAction("opponent-play");
        setAnimationKey((value) => value + 1);
        const nextBotHand = botHand.filter((tile) => tile.id !== move.tile.id);
        setChain((current) => move.side === "left"
          ? [move.oriented, ...current]
          : [...current, move.oriented]);
        setBotHand(nextBotHand);

        if (nextBotHand.length === 0) {
          const result = scoreGapleRound(hand, [], "empty-hand", "bot");
          setRoundResult(result);
          setStatus("bot-won");
          setMessage(`Bot menang. Semua domino bot terpasang dan memperoleh ${result.pointsAwarded} poin.`);
        } else {
          setTurn("player");
          setMessage("Bot memasang domino. Giliran Anda.");
        }
        return;
      }

      if (stock.length > 0) {
        const drawnResult = drawGapleUntilPlayable(botHand, stock, left, right);
        setMotionAction("draw");
        setAnimationKey((value) => value + 1);
        setBotHand(drawnResult.hand);
        setStock(drawnResult.stock);

        if (drawnResult.move) {
          const moveAfterDraw = chooseGapleBotMove(drawnResult.hand, left, right);
          if (!moveAfterDraw) {
            setTurn("player");
            setMessage("Bot mengambil domino tetapi belum menemukan langkah yang dapat dipasang.");
            return;
          }
          const remaining = drawnResult.hand.filter((tile) => tile.id !== moveAfterDraw.tile.id);
          setChain((current) => moveAfterDraw.side === "left"
            ? [moveAfterDraw.oriented, ...current]
            : [...current, moveAfterDraw.oriented]);
          setBotHand(remaining);
          if (remaining.length === 0) {
            const result = scoreGapleRound([], hand, "empty-hand", "bot");
            setRoundResult(result);
            setStatus("bot-won");
            setMessage(`Bot menang setelah mengambil ${drawnResult.drawn.length} domino dan memasang. Skor ronde: ${result.pointsAwarded} poin untuk bot.`);
          } else {
            setTurn("player");
            setMessage(`Bot mengambil ${drawnResult.drawn.length} domino hingga menemukan langkah legal, lalu memasangnya. Giliran Anda.`);
          }
        } else if (!playerCanPlay) {
          const result = scoreGapleRound(hand, drawnResult.hand, "blocked");
          setRoundResult(result);
          setStatus(result.winner === "player" ? "player-won" : result.winner === "bot" ? "bot-won" : "draw");
          setMessage(`Permainan terkunci. Poin sisa Anda ${result.playerPips}, bot ${result.botPips}. Pemenang: ${result.winner}.`);
        } else {
          setTurn("player");
          setMessage("Bot mengambil hingga stok habis tetapi tidak menemukan langkah. Bot pass; giliran Anda.");
        }
        return;
      }

      if (!playerCanPlay) {
        const result = scoreGapleRound(hand, botHand, "blocked");
        setRoundResult(result);
        setStatus(result.winner === "player" ? "player-won" : result.winner === "bot" ? "bot-won" : "draw");
        setMessage(`Permainan terkunci. Poin sisa Anda ${result.playerPips}, bot ${result.botPips}. Pemenang: ${result.winner}.`);
      } else {
        setTurn("player");
        setMessage("Bot tidak memiliki langkah dan stok habis. Bot pass; giliran Anda.");
      }
    }, 650);

    return () => clearTimeout(timer);
  }, [hydrated, appIsActive, turn, status, botHand, stock, left, right, playerCanPlay, hand]);

  const draw = () => {
    if (turn !== "player" || status !== "playing" || !claimAction()) return;
    if (playerCanPlay) {
      setMessage("Anda masih memiliki domino yang bisa dipasang.");
      return;
    }
    if (!stock.length) {
      setMessage("Stok habis. Anda dapat melewati giliran.");
      return;
    }
    selectionFeedback();
    const drawnResult = drawGapleUntilPlayable(hand, stock, left, right);
    setMotionAction("draw");
    setAnimationKey((value) => value + 1);
    setHand(drawnResult.hand);
    setStock(drawnResult.stock);
    setSelected(drawnResult.move?.tile.id ?? null);
    setMessage(drawnResult.move
      ? `Anda mengambil ${drawnResult.drawn.length} domino hingga menemukan langkah legal. Pilih sisi untuk memasang ${drawnResult.move.tile.a}-${drawnResult.move.tile.b}.`
      : `Anda mengambil ${drawnResult.drawn.length} domino; stok habis dan tidak ada langkah legal. Anda boleh pass.`);
  };

  const pass = () => {
    if (turn !== "player" || status !== "playing" || !claimAction()) return;
    if (!canGaplePass(hand, stock, left, right)) {
      setMessage(playerCanPlay
        ? "Anda masih memiliki langkah yang sah; tidak boleh melewati giliran."
        : "Stok masih tersedia. Ambil domino hingga menemukan langkah legal sebelum pass.");
      return;
    }
    if (!botCanPlay) {
      const result = scoreGapleRound(hand, botHand, "blocked");
      setRoundResult(result);
      setStatus(result.winner === "player" ? "player-won" : result.winner === "bot" ? "bot-won" : "draw");
      setMessage(result.winner === "draw"
        ? `Permainan seri. Kedua pemain memiliki ${result.playerPips} poin tersisa.`
        : `Permainan terkunci. ${result.winner === "player" ? "Anda" : "Bot"} menang dengan selisih ${result.pointsAwarded} poin.`);
      return;
    }
    selectionFeedback();
    setTurn("bot");
    setMessage("Anda melewati giliran. Bot akan bermain.");
  };

  const reset = () => {
    if (!claimAction()) return;
    selectionFeedback();
    const next = deal();
    setMotionAction("deal");
    setAnimationKey((value) => value + 1);
    setHand(next.player);
    setBotHand(next.bot);
    setChain(next.chain);
    setStock(next.stock);
    setSelected(null);
    setTurn(next.turn);
    setRoundResult(null);
    setStatus("playing");
    setMessage(next.turn === "player"
      ? "Permainan baru dimulai. Anda memegang domino pembuka."
      : "Permainan baru dimulai. Bot memegang domino pembuka dan akan bermain.");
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
        <Pressable accessibilityRole="button" accessibilityLabel="Kembali ke Game Hub" onPress={() => router.back()}><Text style={s.back}>‹  GAME HUB</Text></Pressable>
        <Text style={s.kicker}>DOMINO TABLE / VS BOT</Text>
        <Text style={s.title}>Gaple</Text>
        <Text style={s.sub}>Mode latihan · satu lawan satu</Text>
        <Text style={s.sub}>{!hydrated ? "Memulihkan sesi..." : restoreNotice === "restored" ? "Sesi sebelumnya dipulihkan dari perangkat ini." : restoreNotice === "invalid" ? "Data sesi tidak valid. Pertandingan baru dimulai." : restoreNotice === "unavailable" ? "Penyimpanan tidak tersedia. Progres mungkin tidak tersimpan." : saveFailed ? "Gagal menyimpan sesi. Periksa ruang penyimpanan perangkat." : "Sesi tersimpan otomatis di perangkat."}</Text>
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
        {roundResult && <View style={s.resultPanel}><Text style={s.resultTitle}>HASIL RONDE</Text><Text style={s.resultText}>Anda: {roundResult.playerPips} · Bot: {roundResult.botPips} poin tersisa</Text><Text style={s.resultText}>Pemenang: {roundResult.winner} · +{roundResult.pointsAwarded} poin</Text></View>}
        <View style={s.opponent}>
          <View><Text style={s.opponentTitle}>LAWAN BOT</Text><Text style={s.opponentSub}>Domino tersembunyi</Text></View>
          <View style={s.opponentCount}><Text style={s.opponentNumber}>{botHand.length}</Text><Text style={s.opponentSub}>keping</Text></View>
          <Text style={s.opponentPoints}>Nilai tangan tersembunyi</Text>
        </View>
        <View style={s.actions}>
          <Pressable accessibilityRole="button" accessibilityLabel="Pasang domino di ujung kiri" accessibilityState={{ disabled: !selected || turn !== "player" || status !== "playing" }} disabled={!selected || turn !== "player" || status !== "playing"} style={[s.action, (!selected || turn !== "player" || status !== "playing") && s.actionDisabled]} onPress={() => {
            const tile = hand.find((item) => item.id === selected);
            if (tile) play(tile, "left");
            else setMessage("Pilih satu domino terlebih dahulu.");
          }}><Text style={s.actionText}>Pasang kiri</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="Pasang domino di ujung kanan" accessibilityState={{ disabled: !selected || turn !== "player" || status !== "playing" }} disabled={!selected || turn !== "player" || status !== "playing"} style={[s.action, (!selected || turn !== "player" || status !== "playing") && s.actionDisabled]} onPress={() => {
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
              onPress={() => { if (turn === "player" && status === "playing") { selectionFeedback(); setSelected(tile.id === selected ? null : tile.id); } }}
            />
          ))}
        </View>
        <View style={s.actions}>
          <Pressable accessibilityRole="button" accessibilityLabel="Ambil domino dari stok" accessibilityState={{ disabled: turn !== "player" || status !== "playing" || playerCanPlay || stock.length === 0 }} disabled={turn !== "player" || status !== "playing" || playerCanPlay || stock.length === 0} style={[s.action, s.drawAction, (turn !== "player" || status !== "playing" || playerCanPlay || stock.length === 0) && s.actionDisabled]} onPress={draw}><Text style={s.actionText}>Ambil domino</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="Lewati giliran" accessibilityState={{ disabled: turn !== "player" || status !== "playing" || !canGaplePass(hand, stock, left, right) }} disabled={turn !== "player" || status !== "playing" || !canGaplePass(hand, stock, left, right)} style={[s.action, s.passAction, (turn !== "player" || status !== "playing" || !canGaplePass(hand, stock, left, right)) && s.actionDisabled]} onPress={pass}><Text style={s.actionText}>Lewati giliran</Text></Pressable>
        </View>
        <Pressable style={s.secondary} onPress={reset}><Text style={s.secondaryText}>Mulai ulang</Text></Pressable>
        <Text style={s.note}>Pembukaan menggunakan domino kembar tertinggi (atau nilai tertinggi jika tidak ada kembar). Pemain mengambil dari stok berulang hingga memiliki langkah legal atau stok habis. Pass hanya diizinkan saat tidak ada langkah dan stok kosong. Kondisi terkunci dinilai dari total pip tersisa; pemenang mendapat selisih poin.</Text>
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
  actionDisabled: { opacity: 0.35 },
  drawAction: { backgroundColor: "#204B43" },
  passAction: { backgroundColor: "#3B3545" },
  row: { flexDirection: "row", justifyContent: "space-between", marginTop: 22, marginBottom: 12 },
  handTitle: { color: "#F4F8FC", fontSize: 11, fontWeight: "900" },
  count: { color: "#91A4B8", fontSize: 10 },
  hand: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 7 },
  secondary: { borderColor: "#31485E", borderWidth: 1, borderRadius: 12, padding: 13, alignItems: "center", marginTop: 13 },
  secondaryText: { color: "#B7C8D8", fontWeight: "800", fontSize: 11 },
  resultPanel: { backgroundColor: "#14283A", borderRadius: 12, padding: 13, marginTop: 13, gap: 5 },
  resultTitle: { color: "#55D6E8", fontSize: 9, fontWeight: "900" },
  resultText: { color: "#D0E2DC", fontSize: 10 },
  note: { color: "#6F849A", fontSize: 9, lineHeight: 15, marginTop: 17 },
});
