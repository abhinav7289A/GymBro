// TanStack Query hooks. After a change, the returned object updates the cache, then Home and
// Report are refetched. The browser never calculates nutrition, targets or workout dates.

import { QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { api, ApiError, getToken, setToken } from "./client";
import type { Choice, Feed, FoodDay, Kind, Lang, Meal, Post, Reason, Unit, User, Workout } from "./types";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      networkMode: "always", // offline requests fail at once and show an error, instead of waiting silently
      staleTime: 30_000,
      retry: (count, error) =>
        count < 2 && (!(error instanceof ApiError) || error.code === "network" || error.retryable),
    },
    mutations: { retry: false, networkMode: "always" },
  },
});

export const keys = {
  me: ["me"] as const,
  home: ["home"] as const,
  report: ["report"] as const,
  workout: (id: string) => ["workout", id] as const,
  sankalp: ["sankalp"] as const,
  checkin: (workoutId: string) => ["checkin", workoutId] as const,
  foodSearch: (q: string) => ["foodSearch", q] as const,
  foodDay: (date: string) => ["foodDay", date] as const,
  contentToday: (kind: Kind) => ["content", kind, "today"] as const,
  contentList: (kind: Kind) => ["content", kind, "list"] as const,
  content: (kind: Kind, slug: string) => ["content", kind, slug] as const,
};

function refreshSummaries(qc: QueryClient) {
  void qc.invalidateQueries({ queryKey: keys.home });
  void qc.invalidateQueries({ queryKey: keys.report });
}

// ---------- Session and profile ----------
export const useMe = () =>
  useQuery({ queryKey: keys.me, queryFn: api.me, enabled: Boolean(getToken()) });

function useStart<V>(start: (v: V) => Promise<{ token: string; user: User }>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: start,
    onSuccess: ({ token, user }) => {
      setToken(token);
      qc.clear();
      qc.setQueryData(keys.me, user);
    },
  });
}
export const useStartDemo = () => useStart(api.startDemo);

export type SignInWay = { lang: Lang } & ({ way: "signup" | "signin"; email: string; password: string } | { way: "google"; credential: string });
export const useSignIn = () => useStart((v: SignInWay) =>
  v.way === "google" ? api.google(v.credential, v.lang)
    : v.way === "signup" ? api.signUp(v.email, v.password, v.lang) : api.signIn(v.email, v.password));
export const useAccountOptions = () => useQuery({ queryKey: ["accountOptions"], queryFn: api.accountOptions, staleTime: Infinity });
export const useSignOut = () => useMutation({ mutationFn: api.signOut });

export function usePatchMe() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.patchMe,
    onSuccess: (user: User, patch) => {
      const old = qc.getQueryData<User>(keys.me);
      qc.setQueryData(keys.me, user);
      if (old && patch.lang && patch.lang !== old.lang) {
        void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" }); // refetch everything
      } else {
        refreshSummaries(qc);
      }
    },
  });
}

export function useDeleteMe() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.deleteMe, onSuccess: () => qc.clear() });
}

// ---------- Home and report ----------
export const useHome = () => useQuery({ queryKey: keys.home, queryFn: api.home });
export const useReport = () => useQuery({ queryKey: keys.report, queryFn: api.report });

// ---------- Workouts ----------
export const useWorkout = (id: string) => useQuery({ queryKey: keys.workout(id), queryFn: () => api.workout(id) });

function useWorkoutMutation<V>(fn: (v: V) => Promise<Workout>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (w) => {
      qc.setQueryData(keys.workout(w.id), w);
      refreshSummaries(qc);
    },
  });
}

export const useLogSet = (workoutId: string) =>
  useWorkoutMutation((v: { exerciseId: string; setNumber: number; reps: number | null; seconds: number | null; weight_kg: number | null }) =>
    api.logSet(workoutId, v.exerciseId, v.setNumber, { reps: v.reps, seconds: v.seconds, weight_kg: v.weight_kg }));

export const useCompleteWorkout = (workoutId: string) => useWorkoutMutation(() => api.completeWorkout(workoutId));

// ---------- Food ----------
export const useFoodDay = (date: string) => useQuery({ queryKey: keys.foodDay(date), queryFn: () => api.foodDay(date) });

function useFoodMutation<V>(fn: (v: V) => Promise<FoodDay>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (day) => {
      qc.setQueryData(keys.foodDay(day.date), day);
      refreshSummaries(qc);
    },
  });
}

export const useAddEntries = () =>
  useFoodMutation((v: { date: string; meal: Meal; items: { food_id: string; quantity: number; unit: Unit }[] }) =>
    api.addEntries(v.date, v.meal, v.items));
export const usePatchEntry = () =>
  useFoodMutation((v: { id: string; quantity: number; unit: Unit }) => api.patchEntry(v.id, v.quantity, v.unit));
export const useDeleteEntry = () => useFoodMutation((id: string) => api.deleteEntry(id));
export const useFoodSearch = (q: string) =>
  useQuery({ queryKey: keys.foodSearch(q), queryFn: () => api.searchFood(q), enabled: q.length > 0 });
export const useParseFood = () => useMutation({ mutationFn: api.parseFood });

// ---------- Comeback Coach ----------
/** Starts a check-in, or returns the open one. A query, so opening the screen sends one request. */
export const useCheckin = (workoutId: string) =>
  useQuery({
    queryKey: keys.checkin(workoutId),
    queryFn: () => api.startCheckin(workoutId),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnReconnect: false,
  });
export const useReply = () => useMutation({ mutationFn: (v: { id: string; said: { text: string } | { reason: Reason } }) => api.reply(v.id, v.said) });
export function useChoose() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; choice: Choice }) => api.choose(v.id, v.choice),
    onSuccess: ({ workout }) => {
      qc.setQueryData(keys.workout(workout.id), workout);
      refreshSummaries(qc);
    },
  });
}

// ---------- Voice ----------
export const useTranscribe = () =>
  useMutation({ mutationFn: (v: { audio: Blob; context: "coach" | "food" }) => api.transcribe(v.audio, v.context) });

// ---------- Sankalp ----------
export const useSankalp = () => useQuery({ queryKey: keys.sankalp, queryFn: api.sankalp });
export function useMakeSankalp() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.makeSankalp,
    onSuccess: ({ sankalp }) => {
      if (!sankalp) return; // not saved: the old one, if any, stays
      qc.setQueryData(keys.sankalp, sankalp);
      void qc.invalidateQueries({ queryKey: keys.home });
    },
  });
}
export function useDeleteSankalp() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.deleteSankalp,
    onSuccess: () => {
      qc.setQueryData(keys.sankalp, null);
      void qc.invalidateQueries({ queryKey: keys.home });
    },
  });
}

// ---------- Lessons ----------
export const useContentToday = (kind: Kind) =>
  useQuery({ queryKey: keys.contentToday(kind), queryFn: () => api.contentToday(kind) });
export const useContentList = (kind: Kind) =>
  useQuery({ queryKey: keys.contentList(kind), queryFn: () => api.contentList(kind) });
export const useContent = (kind: Kind, slug: string) =>
  useQuery({ queryKey: keys.content(kind, slug), queryFn: () => api.content(kind, slug) });
export function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.markRead,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["content"] });
      refreshSummaries(qc);
    },
  });
}

// ---------- Community ----------
export const useRecentWorkouts = (from: string, to: string) =>
  useQuery({ queryKey: ["workouts", from, to], queryFn: () => api.workouts(from, to) });
export const useProfile = () => useQuery({ queryKey: ["community", "me"], queryFn: api.community.me });
export function useSaveProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.community.saveMe,
    onSuccess: (mine) => {
      qc.setQueryData(["community", "me"], mine);
      refreshSummaries(qc); // Home greets people by name
      return Promise.all([qc.invalidateQueries({ queryKey: keys.me }), qc.invalidateQueries({ queryKey: ["community"] })]);
    },
  });
}
/** Only a hint while typing: saving is what claims a username. */
export const useHandleCheck = (handle: string | null) =>
  useQuery({ queryKey: ["handle", handle], queryFn: () => api.community.checkHandle(handle ?? ""), enabled: handle !== null, staleTime: 0, gcTime: 0, retry: false });
export const useShowDetails = () => useCommunityMutation(api.community.show);
export const useRequests = () => useQuery({ queryKey: ["community", "requests"], queryFn: api.community.requests });
export const usePeople = (q: string) => useQuery({ queryKey: ["community", "people", q], queryFn: () => api.community.people(q) });
export const usePerson = (handle: string) =>
  useQuery({ queryKey: ["community", "person", handle], queryFn: () => api.community.person(handle) });
export const usePost = (id: string) => useQuery({ queryKey: ["community", "post", id], queryFn: () => api.community.post(id) });
export const useComments = (id: string) =>
  useQuery({ queryKey: ["community", "comments", id], queryFn: () => api.community.comments(id) });

/** Posts, newest first, a page at a time. `source` is a feed or one person's posts. */
export const useFeed = (source: { scope: "friends" | "discover" } | { handle: string }) =>
  useInfiniteQuery({
    queryKey: ["community", "feed", source],
    queryFn: ({ pageParam }) =>
      "scope" in source ? api.community.feed(source.scope, pageParam) : api.community.personPosts(source.handle, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next,
  });

function useCommunityMutation<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => qc.invalidateQueries({ queryKey: ["community"] }) });
}
export const useFriend = () => useCommunityMutation((v: { handle: string; on: boolean }) => api.community.friend(v.handle, v.on));
export const useBlock = () => useCommunityMutation((v: { handle: string; on: boolean }) => api.community.block(v.handle, v.on));
export const useCreatePost = () => useCommunityMutation(api.community.createPost);
export const useDeletePost = () => useCommunityMutation(api.community.deletePost);
export const useAddComment = (id: string) => useCommunityMutation((text: string) => api.community.addComment(id, text));
export const useDeleteComment = () => useCommunityMutation(api.community.deleteComment);
export const useReportContent = () =>
  useMutation({ mutationFn: (v: { kind: "post" | "comment"; id: string }) => api.community.report(v.kind, v.id) });

/** Puts the returned post into every list that shows it, so the page doesn't jump. */
export function useLike() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; on: boolean }) => api.community.like(v.id, v.on),
    onSuccess: (post: Post) => {
      qc.setQueryData(["community", "post", post.id], post);
      qc.setQueriesData<InfiniteData<Feed>>({ queryKey: ["community", "feed"] }, (old) =>
        old && { ...old, pages: old.pages.map((p) => ({ ...p, posts: p.posts.map((x) => (x.id === post.id ? post : x)) })) });
    },
  });
}
