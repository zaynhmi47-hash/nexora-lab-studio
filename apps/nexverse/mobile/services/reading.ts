import AsyncStorage from '@react-native-async-storage/async-storage';
import { nexverseApiRequest } from './moderation';

export type ReadingProgress = {
  workId: string;
  workSlug: string;
  workTitle: string;
  chapterId: string;
  chapterNumber: number;
  chapterTitle: string;
  positionChars: number;
  progressPercent: number;
  updatedAt: string;
};

export type ReaderPreferences = {
  fontSize: number;
  lineHeight: number;
  theme: 'paper' | 'sepia' | 'dark';
};

const PREFERENCES_KEY = '@nexverse/reader-preferences/v1';
export const DEFAULT_READER_PREFERENCES: ReaderPreferences = {
  fontSize: 17,
  lineHeight: 1.8,
  theme: 'paper',
};

export async function loadReaderPreferences(): Promise<ReaderPreferences> {
  try {
    const raw = await AsyncStorage.getItem(PREFERENCES_KEY);
    if (!raw) return DEFAULT_READER_PREFERENCES;
    const value = JSON.parse(raw) as Partial<ReaderPreferences>;
    return {
      fontSize: typeof value.fontSize === 'number' ? Math.min(26, Math.max(14, value.fontSize)) : 17,
      lineHeight: typeof value.lineHeight === 'number' ? Math.min(2.2, Math.max(1.5, value.lineHeight)) : 1.8,
      theme: value.theme === 'sepia' || value.theme === 'dark' ? value.theme : 'paper',
    };
  } catch {
    return DEFAULT_READER_PREFERENCES;
  }
}

export async function saveReaderPreferences(value: ReaderPreferences): Promise<void> {
  await AsyncStorage.setItem(PREFERENCES_KEY, JSON.stringify(value));
}

export function getReadingProgress(workId: string) {
  return nexverseApiRequest<{ item: ReadingProgress | null }>(
    '/nexverse/reader/progress/' + encodeURIComponent(workId) + '/',
  );
}

export function listReadingProgress() {
  return nexverseApiRequest<{ items: ReadingProgress[] }>('/nexverse/reader/progress/');
}

export function saveReadingProgress(
  workId: string,
  input: { chapterId: string; positionChars: number; progressPercent: number },
) {
  return nexverseApiRequest<{ item: ReadingProgress }>(
    '/nexverse/reader/progress/' + encodeURIComponent(workId) + '/',
    { method: 'PUT', body: JSON.stringify(input) },
  );
}


export type BookmarkedWork = {
  workId: string;
  workSlug: string;
  title: string;
  author: string;
  coverImageUrl: string;
  genre: string;
  bookmarkedAt: string;
};

export function listBookmarkedWorks() {
  return nexverseApiRequest<{ items: BookmarkedWork[] }>('/nexverse/reader/bookmarks/');
}

export function addBookmark(workId: string) {
  return nexverseApiRequest<{ bookmarked: boolean; workId: string }>(
    '/nexverse/reader/bookmarks/' + encodeURIComponent(workId) + '/',
    { method: 'POST', body: '{}' },
  );
}

export function removeBookmark(workId: string) {
  return nexverseApiRequest<{ bookmarked: boolean; workId: string }>(
    '/nexverse/reader/bookmarks/' + encodeURIComponent(workId) + '/',
    { method: 'DELETE' },
  );
}



export type ReaderPositionBookmark = {
  id: string;
  workId: string;
  workSlug: string;
  workTitle: string;
  chapterId: string;
  chapterNumber: number;
  chapterTitle: string;
  positionChars: number;
  label: string;
  createdAt: string;
};

export function listReaderPositionBookmarks() {
  return nexverseApiRequest<{ items: ReaderPositionBookmark[] }>('/nexverse/reader/position-bookmarks/');
}

export function createReaderPositionBookmark(input: {
  chapterId: string;
  positionChars: number;
  label?: string;
}) {
  return nexverseApiRequest<{ id: string; createdAt: string }>(
    '/nexverse/reader/position-bookmarks/',
    { method: 'POST', body: JSON.stringify(input) },
  );
}

export function deleteReaderPositionBookmark(bookmarkId: string) {
  return nexverseApiRequest<{ deleted: boolean; id: string }>(
    '/nexverse/reader/position-bookmarks/' + encodeURIComponent(bookmarkId) + '/',
    { method: 'DELETE' },
  );
}


export type DocumentReadingProgress = {
  documentId: string;
  workId: string;
  currentPage: number;
  totalPages: number;
  progressPercent: number;
  updatedAt: string;
};

export type DocumentPageBookmark = {
  id: string;
  documentId: string;
  pageNumber: number;
  label: string;
  createdAt: string;
};

export function getDocumentReadingProgress(documentId: string) {
  return nexverseApiRequest<{
    item: DocumentReadingProgress | null;
    totalPages: number;
    staleProgress: boolean;
  }>(
    '/nexverse/reader/documents/' + encodeURIComponent(documentId) + '/progress/',
  );
}

export function saveDocumentReadingProgress(documentId: string, currentPage: number) {
  return nexverseApiRequest<{ item: DocumentReadingProgress }>(
    '/nexverse/reader/documents/' + encodeURIComponent(documentId) + '/progress/',
    { method: 'PUT', body: JSON.stringify({ currentPage }) },
  );
}

export function listDocumentPageBookmarks(documentId: string) {
  return nexverseApiRequest<{ items: DocumentPageBookmark[]; totalPages: number }>(
    '/nexverse/reader/documents/' + encodeURIComponent(documentId) + '/page-bookmarks/',
  );
}

export function createDocumentPageBookmark(
  documentId: string,
  input: { pageNumber: number; label?: string },
) {
  return nexverseApiRequest<DocumentPageBookmark>(
    '/nexverse/reader/documents/' + encodeURIComponent(documentId) + '/page-bookmarks/',
    { method: 'POST', body: JSON.stringify(input) },
  );
}

export function deleteDocumentPageBookmark(bookmarkId: string) {
  return nexverseApiRequest<{ deleted: boolean; id: string }>(
    '/nexverse/reader/documents/page-bookmarks/' + encodeURIComponent(bookmarkId) + '/',
    { method: 'DELETE' },
  );
}
