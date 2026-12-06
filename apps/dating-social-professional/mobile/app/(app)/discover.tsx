import { Alert, Image, Pressable, StyleSheet, Text, TextInput, View, useWindowDimensions } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, { runOnJS, useAnimatedStyle, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { useDatingApi } from '@/src/api/provider';
import { useRouter } from 'expo-router';
import { useDatingSession } from '@/src/auth/session';

export default function DiscoverScreen() {
  const api = useDatingApi();
  const router = useRouter();
  const { token, loading: sessionLoading } = useDatingSession();
  const queryClient = useQueryClient();
  const [showFilters, setShowFilters] = useState(false);
  const [interestFilter, setInterestFilter] = useState('');
  const [cityFilter, setCityFilter] = useState('');
  const [intentFilter, setIntentFilter] = useState('');
  const [educationFilter, setEducationFilter] = useState('');
  const [occupationFilter, setOccupationFilter] = useState('');
  const [distanceFilter, setDistanceFilter] = useState('');
  const [appliedFilters, setAppliedFilters] = useState({ interest: '', city: '', intent: '', education: '', occupation: '', distance: '' });
  const [index, setIndex] = useState(0);
  const [swiping, setSwiping] = useState(false);
  const [mediaIndex, setMediaIndex] = useState(0);
  const { width } = useWindowDimensions();
  const translateX = useSharedValue(0);
  const rotate = useSharedValue(0);
  const swipeInFlight = useSharedValue(false);

  const { data, isLoading, isError, error, isFetchingNextPage, isFetchNextPageError, fetchNextPage, hasNextPage, refetch } = useInfiniteQuery({
    queryKey: ['dating', 'discovery', appliedFilters],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.getDiscovery({
      ...Object.fromEntries(Object.entries(appliedFilters).filter(([key, value]) => key !== 'distance' && value)),
      ...(appliedFilters.distance ? { max_distance_km: appliedFilters.distance } : {}),
      ...(pageParam ? { cursor: pageParam } : {}),
      limit: '20',
    }),
    getNextPageParam: (lastPage) => lastPage.nextCursor ?? undefined,
    enabled: !sessionLoading && !!token,
  });

  useEffect(() => {
    setIndex(0);
    setMediaIndex(0);
    translateX.value = 0;
    rotate.value = 0;
  }, [data?.pages[0]]);

  const items = data?.pages.flatMap((page) => page.items) ?? [];
  const current = items[index];
  const next = items[index + 1];
  const { data: mediaData } = useQuery({
    queryKey: ['dating', 'discovery-media', current?.id],
    queryFn: () => api.getProfileMedia(current!.id),
    enabled: !!current?.id,
  });
  const mediaItems = mediaData?.items ?? [];
  const orderedMedia = [...mediaItems].sort((a, b) => a.sortOrder - b.sortOrder);
  const safeMediaIndex = orderedMedia.length ? Math.min(mediaIndex, orderedMedia.length - 1) : 0;
  const currentMedia = orderedMedia[safeMediaIndex];

  useEffect(() => {
    if (!next?.id) return;
    queryClient.prefetchQuery({
      queryKey: ['dating', 'discovery-media', next.id],
      queryFn: () => api.getProfileMedia(next.id),
    });
  }, [api, next?.id, queryClient]);

  const retryDiscovery = () => {
    setIndex(0);
    setMediaIndex(0);
    queryClient.removeQueries({ queryKey: ['dating', 'discovery', appliedFilters] });
    queryClient.invalidateQueries({ queryKey: ['dating', 'discovery', appliedFilters] });
  };

  const applyFilters = () => {
    if (distanceFilter.trim() && (!/^\d+$/.test(distanceFilter.trim()) || Number(distanceFilter) < 1 || Number(distanceFilter) > 500)) {
      Alert.alert('Invalid distance', 'Maximum distance must be a whole number from 1 to 500 km.');
      return;
    }
    setIndex(0);
    setMediaIndex(0);
    setAppliedFilters({ interest: interestFilter.trim(), city: cityFilter.trim(), intent: intentFilter.trim(), education: educationFilter.trim(), occupation: occupationFilter.trim(), distance: distanceFilter.trim() });
  };

  const advance = async () => {
    setMediaIndex(0);
    if (index < items.length - 1) {
      const nextIndex = index + 1;
      setIndex(nextIndex);
      if (nextIndex >= items.length - 3 && hasNextPage && !isFetchingNextPage) {
        void fetchNextPage();
      }
      return;
    }

    // The last visible profile has already been acted on. Move past it even
    // when the next-page request fails, so a failed request cannot expose the
    // same profile for another like/pass action.
    setIndex(items.length);
    if (hasNextPage) {
      await fetchNextPage();
    }
  };

  const resetSwipe = () => {
    swipeInFlight.value = false;
    translateX.value = 0;
    rotate.value = 0;
    setSwiping(false);
  };

  const submitSwipe = async (action: 'like' | 'pass') => {
    if (!current) {
      resetSwipe();
      return;
    }
    try {
      const result = await api.swipe(current.id, action);
      if (result.matched) {
        Alert.alert('It’s a match!', 'You and this person liked each other.');
      }
      advance();
    } catch (error) {
      Alert.alert('Swipe', error instanceof Error ? error.message : 'Unable to process this action.');
    } finally {
      resetSwipe();
    }
  };

  const swipe = (action: 'like' | 'pass') => {
    if (!current || swiping || swipeInFlight.value) return;
    swipeInFlight.value = true;
    setSwiping(true);
    const direction = action === 'like' ? width + 160 : -width - 160;
    translateX.value = withTiming(direction, { duration: 220 }, (finished) => {
      if (finished) runOnJS(submitSwipe)(action);
      else runOnJS(resetSwipe)();
    });
    rotate.value = withTiming(action === 'like' ? 18 : -18, { duration: 220 });
  };

  const panGesture = Gesture.Pan()
    .enabled(!!current && !swiping)
    .onUpdate((event) => {
      translateX.value = event.translationX;
      rotate.value = event.translationX / 18;
    })
    .onEnd((event) => {
      const threshold = Math.max(100, width * 0.25);
      if (Math.abs(event.translationX) > threshold || Math.abs(event.velocityX) > 900) {
        if (swipeInFlight.value) return;
        swipeInFlight.value = true;
        runOnJS(setSwiping)(true);
        const action = event.translationX >= 0 ? 'like' : 'pass';
        const direction = action === 'like' ? width + 160 : -width - 160;
        translateX.value = withTiming(direction, { duration: 220 }, (finished) => {
          if (finished) runOnJS(submitSwipe)(action);
          else runOnJS(resetSwipe)();
        });
        rotate.value = withTiming(action === 'like' ? 18 : -18, { duration: 220 });
      } else {
        translateX.value = withSpring(0);
        rotate.value = withSpring(0);
      }
    });

  const cardAnimatedStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: translateX.value }, { rotate: String(rotate.value) + 'deg' }],
  }));

  const likeOverlayStyle = useAnimatedStyle(() => ({
    opacity: Math.min(1, Math.max(0, translateX.value / 90)),
    transform: [{ rotate: '-12deg' }, { scale: 0.9 + Math.min(0.1, Math.max(0, translateX.value / 900)) }],
  }));

  const passOverlayStyle = useAnimatedStyle(() => ({
    opacity: Math.min(1, Math.max(0, -translateX.value / 90)),
    transform: [{ rotate: '12deg' }, { scale: 0.9 + Math.min(0.1, Math.max(0, -translateX.value / 900)) }],
  }));

  const showSafetyActions = () => {
    if (!current) return;
    Alert.alert('Safety', 'Choose an action for this profile.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Block', style: 'destructive', onPress: async () => { try { await api.blockUser(current.id); advance(); } catch (error) { Alert.alert('Safety', error instanceof Error ? error.message : 'Unable to block profile.'); } } },
      { text: 'Report', onPress: () => showReportActions() },
    ]);
  };

  const showReportActions = () => {
    if (!current) return;
    Alert.alert('Report profile', 'Choose a reason.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Harassment', onPress: async () => { await api.reportUser(current.id, 'harassment'); advance(); } },
      { text: 'Scam', onPress: async () => { await api.reportUser(current.id, 'scam'); advance(); } },
      { text: 'Impersonation', onPress: async () => { await api.reportUser(current.id, 'impersonation'); advance(); } },
      { text: 'Inappropriate', onPress: async () => { await api.reportUser(current.id, 'inappropriate'); advance(); } },
    ]);
  };

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headingGroup}>
          <Text style={styles.eyebrow}>NEXORA · SOCIAL DATING</Text>
          <Text style={styles.title}>Discover</Text>
          <Text style={styles.subtitle}>Meet people who share your story.</Text>
        </View>
        <Pressable accessibilityRole="button" accessibilityLabel="Toggle discovery filters" style={styles.filterToggle} onPress={() => setShowFilters((value) => !value)}>
          <Text style={styles.filterToggleText}>{showFilters ? 'Close' : 'Filters'}</Text>
        </Pressable>
      </View>
      {sessionLoading ? <Text>Loading session…</Text> : null}
      {!sessionLoading && !token ? <Text>Sign in through Nexora Identity to start discovering.</Text> : null}

      {showFilters ? <View style={styles.filters}>
        <View style={styles.filterGrid}>
          <TextInput style={styles.filterInput} value={interestFilter} onChangeText={setInterestFilter} placeholder="Interest" />
          <TextInput style={styles.filterInput} value={cityFilter} onChangeText={setCityFilter} placeholder="City" />
          <TextInput style={styles.filterInput} value={intentFilter} onChangeText={setIntentFilter} placeholder="Intent (dating, relationship, friendship)" autoCapitalize="none" />
          <TextInput style={styles.filterInput} value={educationFilter} onChangeText={setEducationFilter} placeholder="Education" />
          <TextInput style={styles.filterInput} value={occupationFilter} onChangeText={setOccupationFilter} placeholder="Occupation" />
          <TextInput style={styles.filterInput} value={distanceFilter} onChangeText={setDistanceFilter} placeholder="Max distance (km)" keyboardType="number-pad" />
        </View>
        <Pressable style={styles.applyFilter} onPress={applyFilters}><Text>Apply filters</Text></Pressable>
      </View> : null}

      {isLoading ? <Text style={styles.helperText}>Finding people for you…</Text> : null}
      {!isLoading && isFetchingNextPage ? <Text>Loading more profiles…</Text> : null}
      {!isLoading && isError && !isFetchNextPageError && !current ? (
        <View style={styles.emptyState}>
          <Text style={styles.emptyTitle}>Couldn't load profiles</Text>
          <Text style={styles.emptyText}>{error instanceof Error ? error.message : 'Discovery is temporarily unavailable.'}</Text>
          <Pressable style={styles.refreshButton} onPress={() => void refetch()}>
            <Text style={styles.refreshText}>Retry</Text>
          </Pressable>
        </View>
      ) : null}
      {!isLoading && isFetchNextPageError && !current ? (
        <View style={styles.emptyState}>
          <Text style={styles.emptyTitle}>Couldn't load more profiles</Text>
          <Text style={styles.emptyText}>Your previous action was saved. Retry to continue discovering.</Text>
          <Pressable style={styles.refreshButton} onPress={() => void fetchNextPage()}>
            <Text style={styles.refreshText}>Retry loading profiles</Text>
          </Pressable>
        </View>
      ) : null}
      {!isLoading && !isFetchingNextPage && !isError && !isFetchNextPageError && !current ? (
        <View style={styles.emptyState}>
          <Text style={styles.emptyTitle}>No more profiles</Text>
          <Text style={styles.emptyText}>Try changing your filters or refresh discovery to look for new candidates.</Text>
          <Pressable style={styles.refreshButton} onPress={retryDiscovery}>
            <Text style={styles.refreshText}>Refresh discovery</Text>
          </Pressable>
        </View>
      ) : null}

      {current ? (
        <View style={styles.stack}>
          {next ? (
            <View pointerEvents="none" style={[styles.card, styles.nextCard]}>
              <View style={styles.nextCardPlaceholder}>
                <Text style={styles.nextCardLabel}>Next</Text>
                <Text style={styles.nextCardName}>{next.displayName}{next.age !== null ? `, ${next.age}` : ''}</Text>
              </View>
            </View>
          ) : null}
          <GestureDetector gesture={panGesture}>
          <Animated.View style={[styles.card, cardAnimatedStyle]}>
          <Pressable onPress={() => router.push(`/profile/${current.id}`)}>
            <View style={styles.mediaFrame}>
              {currentMedia?.url ? (
                <Image source={{ uri: currentMedia.url }} style={styles.profileImage} resizeMode="cover" />
              ) : (
                <View style={styles.imageFallback}>
                  <Text style={styles.imageFallbackText}>{current.displayName?.trim().charAt(0).toUpperCase() || '?'}</Text>
                </View>
              )}
              {orderedMedia.length > 1 ? (
                <View style={styles.mediaZones}>
                  <Pressable style={styles.mediaZone} onPress={(event) => { event.stopPropagation(); setMediaIndex((value) => Math.max(0, value - 1)); }} accessibilityLabel="Previous profile photo" />
                  <Pressable style={styles.mediaZone} onPress={(event) => { event.stopPropagation(); setMediaIndex((value) => Math.min(orderedMedia.length - 1, value + 1)); }} accessibilityLabel="Next profile photo" />
                </View>
              ) : null}
              {orderedMedia.length > 1 ? (
                <View style={styles.mediaIndicators}>
                  {orderedMedia.map((media, itemIndex) => (
                    <View key={media.id} style={[styles.mediaIndicator, itemIndex === safeMediaIndex && styles.mediaIndicatorActive]} />
                  ))}
                </View>
              ) : null}
              <View style={styles.imageBadge}>
                <Text style={styles.imageBadgeText}>{orderedMedia.length ? (safeMediaIndex + 1) + ' / ' + orderedMedia.length : 'Profile'}</Text>
              </View>
            </View>
            <Text style={styles.position}>{index + 1} / {items.length}</Text>
            <Text style={styles.name}>{current.displayName}{current.age !== null ? `, ${current.age}` : ''}</Text>
            <View style={styles.contextRow}>
              <View style={styles.compatibilityBadge}>
                <Text style={styles.compatibilityText}>{Math.round(current.compatibilityScore)}% match</Text>
              </View>
              {current.distanceKm !== null ? <Text style={styles.contextText}>{current.distanceKm} km away</Text> : current.locationCity ? <Text style={styles.contextText}>{current.locationCity}</Text> : null}
            </View>
            <Text style={styles.intent}>{current.relationshipIntent || 'Open to connect'}</Text>
            <Text style={styles.bio}>{current.bio || 'No bio yet.'}</Text>
            {current.sharedInterests.length ? <Text style={styles.sharedInterests}>Shared interests: {current.sharedInterests.join(' · ')}</Text> : null}
            {current.interests.length ? <Text>Interests: {current.interests.join(' · ')}</Text> : null}
            {current.education ? <Text>Education: {current.education}</Text> : null}
            {current.occupation ? <Text>Work: {current.occupation}</Text> : null}
            {current.locationCity ? <Text>Location: {current.locationCity}</Text> : null}
            <Text style={styles.detailsHint}>Tap to view full profile</Text>
          </Pressable>
          <View style={styles.actions}>
            <Pressable style={styles.passButton} onPress={() => swipe('pass')}><Text>Pass</Text></Pressable>
            <Pressable style={styles.likeButton} onPress={() => swipe('like')}><Text>Like</Text></Pressable>
          </View>
          <Pressable style={styles.safetyButton} onPress={showSafetyActions}><Text>Safety</Text></Pressable>
          <Animated.View pointerEvents="none" style={[styles.swipeOverlay, styles.likeOverlay, likeOverlayStyle]}>
            <Text style={styles.swipeOverlayText}>LIKE</Text>
          </Animated.View>
          <Animated.View pointerEvents="none" style={[styles.swipeOverlay, styles.passOverlay, passOverlayStyle]}>
            <Text style={styles.swipeOverlayText}>PASS</Text>
          </Animated.View>
          </Animated.View>
        </GestureDetector>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, paddingHorizontal: 18, paddingTop: 16, paddingBottom: 18, justifyContent: 'flex-start', gap: 14, backgroundColor: '#F8F7F5' },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  headingGroup: { flex: 1, gap: 2 },
  eyebrow: { color: '#8B7A98', fontSize: 9, fontWeight: '900', letterSpacing: 1.5 },
  subtitle: { color: '#77717D', fontSize: 13 },
  filterToggle: { backgroundColor: '#FFFFFF', borderColor: '#E9E5E2', borderWidth: 1, borderRadius: 999, paddingHorizontal: 16, paddingVertical: 10 },
  filterToggleText: { color: '#5D3C8C', fontSize: 12, fontWeight: '800' },
  helperText: { color: '#77717D', fontSize: 13 },
  stack: { position: 'relative' },
  title: { fontSize: 30, fontWeight: '900', color: '#24212A', letterSpacing: -0.8 },
  card: { padding: 12, backgroundColor: '#FFFFFF', borderColor: '#E9E5E2', borderWidth: 1, borderRadius: 24, gap: 10, shadowColor: '#21182B', shadowOffset: { width: 0, height: 8 }, shadowOpacity: 0.07, shadowRadius: 18, elevation: 3 },
  nextCard: { position: 'absolute', left: 8, right: 8, top: 8, opacity: 0.35, transform: [{ scale: 0.97 }] },
  nextCardPlaceholder: { height: 460, alignItems: 'center', justifyContent: 'center', gap: 8 },
  nextCardLabel: { fontSize: 14, fontWeight: '700', opacity: 0.55, textTransform: 'uppercase' },
  nextCardName: { fontSize: 22, fontWeight: '800' },
  swipeOverlay: { position: 'absolute', top: 28, paddingHorizontal: 14, paddingVertical: 8, borderWidth: 3, borderRadius: 12 },
  likeOverlay: { left: 28, borderColor: '#168a4a', transform: [{ rotate: '-12deg' }] },
  passOverlay: { right: 28, borderColor: '#b3261e', transform: [{ rotate: '12deg' }] },
  swipeOverlayText: { fontSize: 28, fontWeight: '900' },
  mediaFrame: { height: 300, borderRadius: 18, overflow: 'hidden', position: 'relative', backgroundColor: '#F1EFED' },
  profileImage: { width: '100%', height: '100%' },
  imageFallback: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  imageFallbackText: { fontSize: 72, fontWeight: '800', opacity: 0.25 },
  mediaZones: { ...StyleSheet.absoluteFill, flexDirection: 'row' },
  mediaZone: { flex: 1 },
  mediaIndicators: { position: 'absolute', top: 10, left: 12, right: 12, flexDirection: 'row', gap: 4 },
  mediaIndicator: { flex: 1, height: 3, borderRadius: 3, backgroundColor: 'rgba(255,255,255,0.45)' },
  mediaIndicatorActive: { backgroundColor: '#fff' },
  imageBadge: { position: 'absolute', left: 12, bottom: 12, borderRadius: 12, paddingHorizontal: 10, paddingVertical: 6, backgroundColor: 'rgba(0,0,0,0.55)' },
  imageBadgeText: { color: '#fff', fontWeight: '700' },
  position: { opacity: 0.6, marginBottom: 4 },
  name: { fontSize: 25, fontWeight: '900', color: '#24212A', letterSpacing: -0.4 },
  intent: { fontWeight: '700', textTransform: 'capitalize' },
  contextRow: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  compatibilityBadge: { borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5 },
  compatibilityText: { fontWeight: '800' },
  contextText: { opacity: 0.65 },
  sharedInterests: { fontWeight: '700' },
  bio: { fontSize: 14, lineHeight: 20, color: '#514B57' },
  detailsHint: { marginTop: 6, opacity: 0.6 },
  actions: { flexDirection: 'row', gap: 12 },
  passButton: { flex: 1, paddingVertical: 14, backgroundColor: '#F8F7F5', borderColor: '#E9E5E2', borderWidth: 1, borderRadius: 16, alignItems: 'center' },
  likeButton: { flex: 1, paddingVertical: 14, backgroundColor: '#7652A5', borderColor: '#7652A5', borderWidth: 1, borderRadius: 16, alignItems: 'center' },
  filters: { gap: 8 },
  filterGrid: { gap: 8 },
  applyFilter: { alignSelf: 'flex-start', borderWidth: 1, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 9 },
  filterInput: { borderWidth: 1, borderRadius: 12, padding: 12 },
  safetyButton: { alignSelf: 'flex-end', paddingHorizontal: 16, paddingVertical: 10 },
  emptyState: { alignItems: 'center', gap: 10, paddingVertical: 32 },
  emptyTitle: { fontSize: 22, fontWeight: '800' },
  emptyText: { textAlign: 'center', opacity: 0.65, lineHeight: 21 },
  refreshButton: { borderWidth: 1, borderRadius: 12, paddingHorizontal: 16, paddingVertical: 11, marginTop: 4 },
  refreshText: { fontWeight: '700' },
});
