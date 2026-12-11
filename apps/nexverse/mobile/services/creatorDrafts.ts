import AsyncStorage from '@react-native-async-storage/async-storage';

export type CreatorChapterDraft = {
  workId: string;
  chapterId: string;
  baseUpdatedAt: string;
  savedAt: string;
  title: string;
  summary: string;
  content: string;
  freePreview: boolean;
};

const draftKey = (workId: string, chapterId: string) =>
  `nexverse:creator:chapter-draft:${workId}:${chapterId}`;

export async function loadCreatorChapterDraft(
  workId: string,
  chapterId: string,
): Promise<CreatorChapterDraft | null> {
  try {
    const raw = await AsyncStorage.getItem(draftKey(workId, chapterId));
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<CreatorChapterDraft>;
    if (
      value.workId !== workId ||
      value.chapterId !== chapterId ||
      typeof value.baseUpdatedAt !== 'string' ||
      typeof value.savedAt !== 'string' ||
      typeof value.title !== 'string' ||
      typeof value.summary !== 'string' ||
      typeof value.content !== 'string' ||
      typeof value.freePreview !== 'boolean' ||
      value.content.length > 500_000
    ) {
      return null;
    }
    return value as CreatorChapterDraft;
  } catch {
    return null;
  }
}

export async function saveCreatorChapterDraft(draft: CreatorChapterDraft) {
  if (draft.content.length > 500_000) {
    throw new Error('Draf bab melebihi batas penyimpanan lokal.');
  }
  await AsyncStorage.setItem(
    draftKey(draft.workId, draft.chapterId),
    JSON.stringify(draft),
  );
}

export async function clearCreatorChapterDraft(workId: string, chapterId: string) {
  await AsyncStorage.removeItem(draftKey(workId, chapterId));
}
