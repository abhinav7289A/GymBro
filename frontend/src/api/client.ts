// The API client. Same origin as the app; /api is proxied to FastAPI in development.

import type {
  AdminItem, AgentStatus, Audience, Checkin, Comment, Feed, Flagged, Choice, Content, Detail, FriendRequests, HandleCheck, MyProfile, ContentCard, ContentStatus, Food, FoodDay, Home, Kind,
  Lang, LocalText, AdminEnglish, Meal, ParsedFood, Person, PersonPage, Post, Reason, Report, Sankalp, SankalpResult, Unit, User, Workout,
} from "./types";

// ---------- Safe storage: works when localStorage is blocked ----------
const memory = new Map<string, string>();

export const storage = {
  get(key: string): string | null {
    try {
      return window.localStorage.getItem(key) ?? memory.get(key) ?? null;
    } catch {
      return memory.get(key) ?? null;
    }
  },
  set(key: string, value: string): void {
    memory.set(key, value);
    try {
      window.localStorage.setItem(key, value);
    } catch {
      /* storage blocked: memory only */
    }
  },
  remove(key: string): void {
    memory.delete(key);
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* storage blocked */
    }
  },
};

const TOKEN_KEY = "gymbro.token";
export const getToken = () => storage.get(TOKEN_KEY);
export const setToken = (token: string) => storage.set(TOKEN_KEY, token);
export const clearToken = () => storage.remove(TOKEN_KEY);

// ---------- Errors ----------
/** code is an API error code, or "network" when the request never got an answer. */
export class ApiError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number,
    public readonly retryable: boolean,
  ) {
    super(code);
  }
}

export const canRetry = (e: unknown): boolean =>
  e instanceof ApiError ? e.retryable || e.code === "network" : true;

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

// ---------- Requests ----------
async function request<T>(method: string, path: string, body?: unknown, admin?: string): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token && !admin) headers.Authorization = `Bearer ${token}`;
  if (admin) headers["X-Admin-Token"] = admin;
  let init: RequestInit = { method, headers };
  if (body instanceof FormData) {
    init = { ...init, body };
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init = { ...init, body: JSON.stringify(body) };
  }

  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("network", 0, true);
  }
  if (res.status === 204) return undefined as T;
  if (res.ok && res.headers.get("Content-Type")?.startsWith("image/")) return (await res.blob()) as T;
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    if (res.ok) throw new ApiError("network", res.status, true);
  }
  if (!res.ok) {
    const err = (data as { error?: { code?: string; retryable?: boolean } } | null)?.error;
    const e = new ApiError(err?.code ?? "unknown", res.status, Boolean(err?.retryable));
    if (e.code === "unauthorized" && !admin) {
      clearToken();
      onUnauthorized();
    }
    throw e;
  }
  return data as T;
}

const enc = encodeURIComponent;
interface SignedIn { token: string; user: User }

export const api = {
  // Session and profile
  startDemo: (lang: Lang) => request<SignedIn>("POST", "/session", { lang, demo: true }),
  accountOptions: () => request<{ google_client_id: string | null }>("GET", "/account/options"),
  signUp: (email: string, password: string, lang: Lang) => request<SignedIn>("POST", "/account/signup", { email, password, lang }),
  signIn: (email: string, password: string) => request<SignedIn>("POST", "/account/signin", { email, password }),
  google: (credential: string, lang: Lang) => request<SignedIn>("POST", "/account/google", { credential, lang }),
  signOut: () => request<void>("POST", "/account/signout"),
  me: () => request<User>("GET", "/me"),
  patchMe: (patch: Partial<Pick<User, "name" | "lang" | "goal" | "gym_days" | "gym_time" | "diet" | "body" | "targets">>) =>
    request<User>("PATCH", "/me", patch),
  deleteMe: () => request<void>("DELETE", "/me"),
  languages: () => request<{ id: Lang; name: string }[]>("GET", "/languages"),

  // Home and report
  home: () => request<Home>("GET", "/home"),
  report: () => request<Report>("GET", "/report"),

  // Voice
  transcribe: (audio: Blob, context: "coach" | "food") => {
    const form = new FormData();
    const ext = audio.type.includes("mp4") ? "mp4" : audio.type.includes("ogg") ? "ogg" : "webm";
    form.append("audio", audio, `recording.${ext}`);
    form.append("context", context);
    return request<{ text: string }>("POST", "/transcribe", form);
  },

  // Workouts
  workouts: (from: string, to: string) => request<Workout[]>("GET", `/workouts?from=${enc(from)}&to=${enc(to)}`),
  workout: (id: string) => request<Workout>("GET", `/workouts/${enc(id)}`),
  logSet: (id: string, exerciseId: string, setNumber: number,
           values: { reps: number | null; seconds: number | null; weight_kg: number | null }) =>
    request<Workout>("PUT", `/workouts/${enc(id)}/exercises/${enc(exerciseId)}/sets/${setNumber}`, values),
  completeWorkout: (id: string) => request<Workout>("POST", `/workouts/${enc(id)}/complete`),

  // Food
  parseFood: (text: string) => request<{ items: ParsedFood[]; not_found: string[] }>("POST", "/food/parse", { text }),
  searchFood: (q: string) => request<Food[]>("GET", `/food/search?q=${enc(q)}`),
  foodDay: (date: string) => request<FoodDay>("GET", `/food/days/${enc(date)}`),
  addEntries: (date: string, meal: Meal, items: { food_id: string; quantity: number; unit: Unit }[]) =>
    request<FoodDay>("POST", "/food/entries", { date, meal, items }),
  patchEntry: (id: string, quantity: number, unit: Unit) =>
    request<FoodDay>("PATCH", `/food/entries/${enc(id)}`, { quantity, unit }),
  deleteEntry: (id: string) => request<FoodDay>("DELETE", `/food/entries/${enc(id)}`),

  // Comeback Coach
  startCheckin: (workoutId: string) => request<Checkin>("POST", "/checkins", { workout_id: workoutId }),
  reply: (id: string, said: { text: string } | { reason: Reason }) => request<Checkin>("POST", `/checkins/${enc(id)}/reply`, said),
  choose: (id: string, choice: Choice) =>
    request<{ checkin: Checkin; workout: Workout }>("POST", `/checkins/${enc(id)}/choose`, { choice }),

  // Sankalp
  sankalp: () => request<Sankalp | null>("GET", "/sankalp"),
  makeSankalp: (v: { promise: string } & ({ obstacle: string } | { reason: Reason })) => request<SankalpResult>("PUT", "/sankalp", v),
  deleteSankalp: () => request<void>("DELETE", "/sankalp"),

  // Lessons and exercise guides
  contentToday: (kind: Kind) => request<Content>("GET", `/content/${kind}/today`),
  contentList: (kind: Kind) => request<ContentCard[]>("GET", `/content/${kind}`),
  content: (kind: Kind, slug: string) => request<Content>("GET", `/content/${kind}/${enc(slug)}`),
  markRead: (slug: string) => request<void>("POST", `/content/lessons/${enc(slug)}/read`),

  // Community
  community: {
    me: () => request<MyProfile>("GET", "/community/me"),
    saveMe: (p: { handle: string; name: string; bio: string }) => request<MyProfile>("PUT", "/community/me", p),
    checkHandle: (handle: string) => request<HandleCheck>("GET", `/community/handle?q=${enc(handle)}`),
    show: (fields: Detail[]) => request<MyProfile>("PUT", "/community/me/show", { fields }),
    requests: () => request<FriendRequests>("GET", "/community/requests"),
    feed: (scope: "friends" | "discover", before: string | null) =>
      request<Feed>("GET", `/community/feed?scope=${scope}${before ? `&before=${enc(before)}` : ""}`),
    people: (q: string) => request<Person[]>("GET", `/community/people?q=${enc(q)}`),
    person: (handle: string) => request<PersonPage>("GET", `/community/people/${enc(handle)}`),
    personPosts: (handle: string, before: string | null) =>
      request<Feed>("GET", `/community/people/${enc(handle)}/posts${before ? `?before=${enc(before)}` : ""}`),
    friend: (handle: string, on: boolean) => request<PersonPage>(on ? "PUT" : "DELETE", `/community/people/${enc(handle)}/friend`),
    block: (handle: string, on: boolean) => request<PersonPage>(on ? "PUT" : "DELETE", `/community/people/${enc(handle)}/block`),
    createPost: (p: { kind: Post["kind"]; title: string | null; text: string; audience: Audience; workout_id: string | null; photos: string[] }) =>
      request<Post>("POST", "/community/posts", p),
    photo: (id: string, admin?: string) => request<Blob>("GET", `/${admin ? "admin" : "community"}/photos/${enc(id)}`, undefined, admin),
    post: (id: string) => request<Post>("GET", `/community/posts/${enc(id)}`),
    deletePost: (id: string) => request<void>("DELETE", `/community/posts/${enc(id)}`),
    like: (id: string, on: boolean) => request<Post>(on ? "PUT" : "DELETE", `/community/posts/${enc(id)}/like`),
    comments: (id: string) => request<Comment[]>("GET", `/community/posts/${enc(id)}/comments`),
    addComment: (id: string, text: string) => request<Comment[]>("POST", `/community/posts/${enc(id)}/comments`, { text }),
    deleteComment: (id: string) => request<void>("DELETE", `/community/comments/${enc(id)}`),
    report: (kind: "post" | "comment", id: string) => request<void>("POST", `/community/${kind}s/${enc(id)}/report`),
  },

  // Admin (token kept in memory only, by the caller)
  admin: {
    list: (token: string) =>
      request<{ items: AdminItem[]; topics: { slug: string; title: string }[] }>("GET", "/admin/content", undefined, token),
    draft: (token: string, slug: string) =>
      request<{ status: ContentStatus }>("POST", `/admin/lessons/${enc(slug)}/draft`, undefined, token),
    put: (token: string, kind: Kind, slug: string,
          body: { english: AdminEnglish } | { translations: { hi?: LocalText; bn?: LocalText } }) =>
      request<AdminItem>("PUT", `/admin/content/${kind}/${enc(slug)}`, body, token),
    approve: (token: string, kind: Kind, slug: string) =>
      request<{ status: ContentStatus }>("POST", `/admin/content/${kind}/${enc(slug)}/approve`, undefined, token),
    video: (token: string, kind: Kind, slug: string, url: string | null) =>
      request<AdminItem>("PUT", `/admin/content/${kind}/${enc(slug)}/video`, { url }, token),
    agent: (token: string) => request<AgentStatus>("GET", "/admin/agent", undefined, token),
    runAgent: (token: string) => request<AgentStatus>("POST", "/admin/agent/run", undefined, token),
    reports: (token: string) => request<Flagged[]>("GET", "/admin/reports", undefined, token),
    moderate: (token: string, kind: Flagged["kind"], id: string, action: "keep" | "remove") =>
      request<void>("POST", `/admin/reports/${kind}/${enc(id)}/${action}`, undefined, token),
    publish: (token: string, kind: Kind, slug: string) =>
      request<{ status: ContentStatus }>("POST", `/admin/content/${kind}/${enc(slug)}/publish`, undefined, token),
  },
};
