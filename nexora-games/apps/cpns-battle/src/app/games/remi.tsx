import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AppState, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Haptics from "expo-haptics";
import { loadGameSession, saveGameSession } from "@/lib/game-session-storage";
import { GameTableScene } from "@/components/three-d/game-table-scene";
import {
  chooseRemiBotDiscard,
  chooseRemiBotDraw,
  createRemiDeck,
  getRemiDeadwood,
  scoreRemiRound,
  validateRemiMeld,
  type RemiCard,
  type RemiMeld,
  type RemiRoundResult,
} from "@nexora/game-core";

type Turn = "player" | "bot";
type Phase = "draw" | "discard";
type Status = "playing" | "round-ended";
type MatchScore = { player: number; bot: number };
type RemiSession = {
  deck: RemiCard[];
  hand: RemiCard[];
  botHand: RemiCard[];
  selected: string[];
  discard: RemiCard[];
  tableMelds: RemiMeld[];
  roundResult: RemiRoundResult | null;
  matchScore: MatchScore;
  roundNumber: number;
  turn: Turn;
  phase: Phase;
  status: Status;
  message: string;
  animationKey: number;
  motionAction: "deal" | "draw" | "discard" | "opponent-play";
};
const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isRemiCard = (value: unknown): value is RemiCard => {
  if (!isRecord(value)) return false;
  const suits = ["♠", "♥", "♦", "♣"];
  const ranks = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];
  if (typeof value.rank !== "string" || typeof value.suit !== "string" ||
      typeof value.color !== "string" || typeof value.id !== "string") return false;
  if (!ranks.includes(value.rank) || !suits.includes(value.suit)) return false;
  const expectedColor = ["♥", "♦"].includes(value.suit) ? "#D94A62" : "#172333";
  return value.id === value.rank + value.suit && value.color === expectedColor;
};

const isRemiSession = (value: unknown): value is RemiSession => {
  if (!isRecord(value) || !Array.isArray(value.deck) || !Array.isArray(value.hand) ||
      !Array.isArray(value.botHand) || !Array.isArray(value.selected) ||
      !Array.isArray(value.discard) || !Array.isArray(value.tableMelds)) return false;
  if (![...value.deck, ...value.hand, ...value.botHand, ...value.discard].every(isRemiCard)) return false;
  if (!value.tableMelds.every((meld: unknown) => {
    if (!isRecord(meld) || !Array.isArray(meld.cards) || !meld.cards.every(isRemiCard)) return false;
    const ids = meld.cards.map((card: RemiCard) => card.id);
    return (meld.kind === "set" || meld.kind === "run") &&
      typeof meld.id === "string" && meld.id === [...ids].sort().join("|") &&
      new Set(ids).size === ids.length && ids.length >= 3;
  })) return false;
  const allIds = [
    ...value.deck, ...value.hand, ...value.botHand, ...value.discard,
    ...value.tableMelds.flatMap((meld: RemiMeld) => meld.cards),
  ].map((card: RemiCard) => card.id);
  if (allIds.length !== 52 || new Set(allIds).size !== 52) return false;
  if (!value.selected.every((id: unknown) => typeof id === "string" && value.hand.some((card: RemiCard) => card.id === id))) return false;
  if (!isRecord(value.matchScore) || !Number.isInteger(value.matchScore.player) ||
      !Number.isInteger(value.matchScore.bot) || (value.matchScore.player as number) < 0 ||
      (value.matchScore.bot as number) < 0) return false;
  if (!Number.isInteger(value.roundNumber) || (value.roundNumber as number) < 1 ||
      !Number.isInteger(value.animationKey) || (value.animationKey as number) < 0) return false;
  if (value.roundResult !== null && (!isRecord(value.roundResult) ||
      !["player", "bot", "draw"].includes(String(value.roundResult.winner)) ||
      ![value.roundResult.playerDeadwood, value.roundResult.botDeadwood,
        value.roundResult.playerScore, value.roundResult.botScore].every(Number.isFinite))) return false;
  return (value.turn === "player" || value.turn === "bot") &&
    (value.phase === "draw" || value.phase === "discard") &&
    (value.status === "playing" || value.status === "round-ended") &&
    (value.status === "round-ended") === (value.roundResult !== null) &&
    typeof value.message === "string" &&
    ["deal", "draw", "discard", "opponent-play"].includes(String(value.motionAction));
};

const deal = () => {
  const cards = createRemiDeck();
  return {
    player: cards.slice(0, 7),
    bot: cards.slice(7, 14),
    deck: cards.slice(14),
  };
};

function CardFace({ card, selected, onPress }: {
  card: RemiCard;
  selected: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Kartu ${card.rank} ${card.suit}${selected ? ", dipilih" : ""}`} accessibilityState={{ selected }} onPress={onPress} style={[s.card, selected && s.selected]}>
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
  const [discard, setDiscard] = useState<RemiCard[]>([]);
  const [tableMelds, setTableMelds] = useState<RemiMeld[]>([]);
  const [roundResult, setRoundResult] = useState<RemiRoundResult | null>(null);
  const [matchScore, setMatchScore] = useState<MatchScore>({ player: 0, bot: 0 });
  const [roundNumber, setRoundNumber] = useState(1);
  const [turn, setTurn] = useState<Turn>("player");
  const [phase, setPhase] = useState<Phase>("draw");
  const [status, setStatus] = useState<Status>("playing");
  const [message, setMessage] = useState("Giliran Anda. Ambil satu kartu dari tumpukan.");
  const [animationKey, setAnimationKey] = useState(0);
  const [motionAction, setMotionAction] = useState<"deal" | "draw" | "discard" | "opponent-play">("deal");
  const [hydrated, setHydrated] = useState(false);
  const [appIsActive, setAppIsActive] = useState(AppState.currentState !== "background" && AppState.currentState !== "inactive");
  const [saveFailed, setSaveFailed] = useState(false);
  const [restoreNotice, setRestoreNotice] = useState<"restored" | "invalid" | "unavailable" | "missing">("missing");
  const sessionRef = useRef<RemiSession | null>(null);
  const lastActionAt = useRef(0);

  const session: RemiSession = {
    deck, hand, botHand, selected, discard, tableMelds, roundResult,
    matchScore, roundNumber, turn, phase, status, message, animationKey, motionAction,
  };
  sessionRef.current = session;

  useEffect(() => {
    let active = true;
    void loadGameSession("remi", isRemiSession).then((saved) => {
      if (!active) return;
      setRestoreNotice(saved.status);
      if (saved.status === "restored") {
        const state = saved.state;
        setDeck(state.deck);
        setHand(state.hand);
        setBotHand(state.botHand);
        setSelected(state.selected);
        setDiscard(state.discard);
        setTableMelds(state.tableMelds);
        setRoundResult(state.roundResult);
        setMatchScore(state.matchScore);
        setRoundNumber(state.roundNumber);
        setTurn(state.turn);
        setPhase(state.phase);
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
    void saveGameSession("remi", session).then(() => {
      if (active) setSaveFailed(false);
    }).catch(() => {
      if (active) setSaveFailed(true);
    });
    return () => { active = false; };
  }, [hydrated, deck, hand, botHand, selected, discard, tableMelds, roundResult, matchScore, roundNumber, turn, phase, status, message, animationKey, motionAction]);

  useEffect(() => {
    if (!hydrated) return;
    const subscription = AppState.addEventListener("change", (state) => {
      if ((state === "background" || state === "inactive") && sessionRef.current) {
        void saveGameSession("remi", sessionRef.current).catch(() => undefined);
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

  const finishRound = useCallback((result: RemiRoundResult, reason: string) => {
    if (status !== "playing") return;
    setRoundResult(result);
    setMatchScore((current) => ({
      player: current.player + result.playerScore,
      bot: current.bot + result.botScore,
    }));
    setStatus("round-ended");
    setSelected([]);
    setMessage(reason);
  }, [status]);

  const draw = (fromDiscard = false) => {
    if (turn !== "player" || phase !== "draw" || status !== "playing" || !claimAction()) return;
    selectionFeedback();
    if (fromDiscard && discard.length > 0) {
      const [top, ...remaining] = discard;
      setMotionAction("draw");
      setAnimationKey((value) => value + 1);
      setHand((current) => [...current, top]);
      setDiscard(remaining);
      setPhase("discard");
      setMessage("Kartu teratas dari buangan diambil. Pilih kartu untuk dibuang atau bentuk kombinasi.");
      return;
    }
    if (deck.length === 0) {
      finishRound(scoreRemiRound(hand, botHand), "Tumpukan habis. Skor deadwood menentukan hasil ronde.");
      return;
    }
    setMotionAction("draw");
    setAnimationKey((value) => value + 1);
    setHand((current) => [...current, deck[0]]);
    setDeck((current) => current.slice(1));
    setPhase("discard");
    setMessage("Kartu diambil. Anda dapat memvalidasi dan meletakkan meld sebelum membuang satu kartu.");
  };

  const drop = () => {
    if (turn !== "player" || phase !== "discard" || status !== "playing" || !claimAction()) return;
    if (selected.length !== 1) {
      setMessage("Pilih tepat satu kartu untuk dibuang.");
      return;
    }
    const card = hand.find((item) => item.id === selected[0]);
    if (!card) return;
    const remaining = hand.filter((item) => item.id !== card.id);
    successFeedback();
    setMotionAction("discard");
    setAnimationKey((value) => value + 1);
    setHand(remaining);
    setDiscard((current) => [card, ...current]);
    setSelected([]);
    if (remaining.length === 0) {
      finishRound(scoreRemiRound([], botHand), "Anda menghabiskan kartu. Ronde selesai.");
      return;
    }
    setTurn("bot");
    setPhase("draw");
    setMessage("Kartu dibuang. Bot sedang mengambil dan memilih kartu.");
  };

  const layMeld = () => {
    if (turn !== "player" || phase !== "discard" || status !== "playing" || !claimAction()) return;
    const cards = hand.filter((card) => selected.includes(card.id));
    const validation = validateRemiMeld(cards);
    if (!validation.valid) {
      setMessage(validation.reason);
      return;
    }
    successFeedback();
    const meld: RemiMeld = {
      id: cards.map((card) => card.id).sort().join("|"),
      kind: validation.kind,
      cards,
    };
    const remaining = hand.filter((card) => !selected.includes(card.id));
    setTableMelds((current) => [...current, meld]);
    setHand(remaining);
    setSelected([]);
    if (remaining.length === 0) {
      finishRound(scoreRemiRound([], botHand), "Semua kartu Anda membentuk meld. Ronde selesai.");
      return;
    }
    setMessage(`${validation.kind.toUpperCase()} diletakkan di meja. Buang satu kartu untuk mengakhiri giliran.`);
  };

  const validateMeld = () => {
    if (turn !== "player" || phase !== "discard" || status !== "playing" || !claimAction()) return;
    selectionFeedback();
    const cards = hand.filter((card) => selected.includes(card.id));
    const result = validateRemiMeld(cards);
    setMessage(result.valid
      ? `Kombinasi valid: ${result.kind === "set" ? "SET" : "RUN"}.`
      : result.reason);
  };

  useEffect(() => {
    if (!hydrated || !appIsActive || turn !== "bot" || status !== "playing") return;
    const timer = setTimeout(() => {
      const discardTop = discard[0] ?? null;
      if (deck.length === 0 && !discardTop) {
        finishRound(scoreRemiRound(hand, botHand), "Tumpukan dan buangan habis. Skor deadwood menentukan hasil ronde.");
        return;
      }

      const takeDiscard = Boolean(discardTop) &&
        (deck.length === 0 || chooseRemiBotDraw(botHand, discardTop) === "discard");
      const drawnCard = takeDiscard ? discardTop! : deck[0];
      const nextBotHand = [...botHand, drawnCard];
      const nextDeck = takeDiscard ? deck : deck.slice(1);
      const nextDiscard = takeDiscard ? discard.slice(1) : discard;
      const discardedCard = chooseRemiBotDiscard(nextBotHand);
      if (!discardedCard) {
        finishRound(scoreRemiRound(hand, botHand), "Bot tidak memiliki kartu untuk melanjutkan. Ronde selesai.");
        return;
      }
      const remainingBot = nextBotHand.filter((card) => card.id !== discardedCard.id);
      setMotionAction("opponent-play");
      setAnimationKey((value) => value + 1);
      setBotHand(remainingBot);
      setDeck(nextDeck);
      setDiscard([discardedCard, ...nextDiscard]);
      if (getRemiDeadwood(remainingBot) === 0) {
        finishRound(scoreRemiRound(hand, remainingBot), "Bot menyelesaikan seluruh kartu dalam kombinasi.");
        return;
      }
      setTurn("player");
      setPhase("draw");
      setMessage(takeDiscard
        ? "Bot mengambil kartu buangan dan membuang satu kartu. Giliran Anda."
        : "Bot mengambil dari tumpukan dan membuang satu kartu. Giliran Anda.");
    }, 650);
    return () => clearTimeout(timer);
  }, [hydrated, appIsActive, turn, status, botHand, deck, discard, hand, finishRound]);

  const startNextRound = (skipActionGuard = false) => {
    if (!skipActionGuard && !claimAction()) return;
    selectionFeedback();
    const next = deal();
    setMotionAction("deal");
    setAnimationKey((value) => value + 1);
    setHand(next.player);
    setBotHand(next.bot);
    setDeck(next.deck);
    setDiscard([]);
    setTableMelds([]);
    setRoundResult(null);
    setSelected([]);
    setTurn("player");
    setPhase("draw");
    setStatus("playing");
    setRoundNumber((value) => value + 1);
    setMessage("Ronde baru dimulai. Giliran Anda.");
  };

  const resetMatch = () => {
    if (!claimAction()) return;
    selectionFeedback();
    setMatchScore({ player: 0, bot: 0 });
    startNextRound(true);
    setRoundNumber(1);
  };

  const statusLabel = status === "round-ended"
    ? "RONDE BERAKHIR"
    : turn === "player"
      ? phase === "draw" ? "GILIRAN ANDA · AMBIL" : "GILIRAN ANDA · BUANG"
      : "GILIRAN BOT";

  const winnerLabel = roundResult?.winner === "player"
    ? "ANDA MENANG"
    : roundResult?.winner === "bot" ? "BOT MENANG" : "SERI";

  return (
    <SafeAreaView style={s.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={s.page}>
        <Pressable accessibilityRole="button" accessibilityLabel="Kembali ke Game Hub" onPress={() => router.back()}><Text style={s.back}>‹  GAME HUB</Text></Pressable>
        <Text style={s.kicker}>CARD TABLE / VS BOT</Text>
        <Text style={s.title}>Remi</Text>
        <Text style={s.sub}>Mode latihan · Gin-style · 7 kartu</Text>
        <Text style={s.sub}>{!hydrated ? "Memulihkan sesi..." : restoreNotice === "restored" ? "Sesi sebelumnya dipulihkan dari perangkat ini." : restoreNotice === "invalid" ? "Data sesi tidak valid. Pertandingan baru dimulai." : restoreNotice === "unavailable" ? "Penyimpanan tidak tersedia. Progres mungkin tidak tersimpan." : saveFailed ? "Gagal menyimpan sesi. Periksa ruang penyimpanan perangkat." : "Sesi tersimpan otomatis di perangkat."}</Text>
        <View style={s.scoreStrip}>
          <View><Text style={s.scoreCaption}>SKOR ANDA</Text><Text style={s.scoreValue}>{matchScore.player}</Text></View>
          <View style={s.roundPill}><Text style={s.roundText}>RONDE {roundNumber}</Text></View>
          <View style={s.scoreRight}><Text style={s.scoreCaption}>SKOR BOT</Text><Text style={s.scoreValue}>{matchScore.bot}</Text></View>
        </View>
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
                setSelected((current) => current.includes(id)
                  ? current.filter((value) => value !== id)
                  : [...current, id]);
              }
            }}
          />
        </View>
        <View style={s.table}>
          <Text style={s.tableLabel}>AREA KARTU</Text>
          <View style={s.piles}>
            <Pressable style={s.deck} onPress={() => draw(false)} disabled={status !== "playing" || turn !== "player" || phase !== "draw" || deck.length === 0}>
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
          <Text style={s.message}>{message}</Text>
          {discard.length > 0 && <Pressable style={s.takeDiscard} onPress={() => draw(true)} disabled={status !== "playing" || turn !== "player" || phase !== "draw"}><Text style={s.takeDiscardText}>AMBIL KARTU BUANGAN</Text></Pressable>}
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
                selectionFeedback();
                setSelected((current) => current.includes(card.id)
                  ? current.filter((id) => id !== card.id)
                  : [...current, card.id]);
              }}
            />
          ))}
        </View>
        <View style={s.meldArea}>
          <Text style={s.tableLabel}>KOMBINASI DI MEJA · {tableMelds.length}</Text>
          {tableMelds.map((meld) => <Text key={meld.id} style={s.meldText}>{meld.kind.toUpperCase()}: {meld.cards.map((card) => card.rank + card.suit).join("  ")}</Text>)}
        </View>
        <Text style={s.deadwood}>Deadwood tangan: {getRemiDeadwood(hand)} poin</Text>
        {roundResult && (
          <View style={s.resultPanel}>
            <Text style={s.resultKicker}>HASIL RONDE {roundNumber}</Text>
            <Text style={s.resultTitle}>{winnerLabel}</Text>
            <View style={s.resultGrid}>
              <View style={s.resultCell}><Text style={s.resultLabel}>DEADWOOD ANDA</Text><Text style={s.resultNumber}>{roundResult.playerDeadwood}</Text><Text style={s.resultPoints}>+{roundResult.playerScore} poin</Text></View>
              <View style={s.resultCell}><Text style={s.resultLabel}>DEADWOOD BOT</Text><Text style={s.resultNumber}>{roundResult.botDeadwood}</Text><Text style={s.resultPoints}>+{roundResult.botScore} poin</Text></View>
            </View>
            <Text style={s.totalScore}>TOTAL PERTANDINGAN  ·  {matchScore.player} — {matchScore.bot}</Text>
            <Pressable style={s.primary} onPress={startNextRound}><Text style={s.primaryText}>MAINKAN RONDE BERIKUTNYA</Text></Pressable>
            <Pressable style={s.secondary} onPress={resetMatch}><Text style={s.secondaryText}>RESET PERTANDINGAN</Text></Pressable>
          </View>
        )}
        <Pressable style={s.primary} onPress={validateMeld} disabled={turn !== "player" || phase !== "discard" || status !== "playing"}>
          <Text style={s.primaryText}>Validasi kombinasi terpilih</Text>
        </Pressable>
        <Pressable style={s.primary} onPress={layMeld} disabled={turn !== "player" || phase !== "discard" || status !== "playing"}>
          <Text style={s.primaryText}>Letakkan SET / RUN ke meja</Text>
        </Pressable>
        <Pressable style={s.primary} onPress={drop} disabled={turn !== "player" || phase !== "discard" || status !== "playing"}>
          <Text style={s.primaryText}>Buang satu kartu terpilih</Text>
        </Pressable>
        {status === "playing" && <Pressable style={s.secondary} onPress={resetMatch}><Text style={s.secondaryText}>Akhiri dan reset pertandingan</Text></Pressable>}
        <Text style={s.note}>Mode latihan menggunakan aturan Gin-style tujuh kartu. Skor ronde dihitung dari deadwood; deadwood nol mendapat bonus 25 poin. Skor pertandingan terakumulasi antar ronde. Bot dapat mengambil kartu buangan jika meningkatkan potensi kombinasi.</Text>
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
  scoreStrip: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", backgroundColor: "#14283A", borderRadius: 13, padding: 13, marginTop: 16 },
  scoreCaption: { color: "#91A4B8", fontSize: 8, fontWeight: "800" },
  scoreValue: { color: "#F4F8FC", fontSize: 21, fontWeight: "900", marginTop: 3 },
  scoreRight: { alignItems: "flex-end" },
  roundPill: { backgroundColor: "#203D52", borderRadius: 20, paddingHorizontal: 11, paddingVertical: 7 },
  roundText: { color: "#55D6E8", fontSize: 8, fontWeight: "900" },
  status: { flexDirection: "row", justifyContent: "space-between", backgroundColor: "#14283A", borderRadius: 12, padding: 12, marginTop: 10 },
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
  takeDiscard: { marginTop: 12, alignSelf: "center", borderWidth: 1, borderColor: "#9ADBC7", borderRadius: 9, padding: 9 },
  takeDiscardText: { color: "#D0E2DC", fontSize: 8, fontWeight: "900" },
  meldArea: { backgroundColor: "#14283A", borderRadius: 12, padding: 12, marginTop: 16, gap: 6 },
  meldText: { color: "#9ADBC7", fontSize: 10 },
  deadwood: { color: "#B7C8D8", fontSize: 10, marginTop: 12 },
  resultPanel: { backgroundColor: "#14283A", borderColor: "#31536B", borderWidth: 1, borderRadius: 16, padding: 15, marginTop: 16 },
  resultKicker: { color: "#55D6E8", fontSize: 8, fontWeight: "900", letterSpacing: 1.2 },
  resultTitle: { color: "#F4F8FC", fontSize: 20, fontWeight: "900", marginTop: 5 },
  resultGrid: { flexDirection: "row", gap: 10, marginTop: 13 },
  resultCell: { flex: 1, backgroundColor: "#0D1D2C", borderRadius: 10, padding: 11 },
  resultLabel: { color: "#91A4B8", fontSize: 7, fontWeight: "900" },
  resultNumber: { color: "#F4F8FC", fontSize: 22, fontWeight: "900", marginTop: 4 },
  resultPoints: { color: "#9ADBC7", fontSize: 9, marginTop: 2 },
  totalScore: { color: "#D0E2DC", fontSize: 9, fontWeight: "900", marginTop: 14 },
  note: { color: "#6F849A", fontSize: 9, lineHeight: 15, marginTop: 17 },
});
