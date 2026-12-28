// Copied from the API contract in frontend.md / backend.md. Change both specs together.

export type Lang = "en" | "hi" | "bn";
export type Goal = "stay_fit" | "get_stronger" | "build_muscle" | "lose_fat";
export type Diet = "vegetarian" | "eggetarian" | "non_vegetarian" | "vegan";
export type Day = "mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun";
export type Meal = "breakfast" | "lunch" | "snack" | "dinner";
export type Unit = "piece" | "katori" | "cup" | "glass" | "tbsp" | "tsp" | "gram";

export interface Body { age: number; sex: "female" | "male"; height_cm: number; weight_kg: number }

export interface User {
  id: string;
  name: string | null;
  handle: string | null; // the username; null until onboarding asks for it
  email: string | null; // null for demo users
  lang: Lang;
  goal: Goal | null;
  gym_days: Day[];
  gym_time: string | null; // "19:00"
  diet: Diet | null;
  body: Body | null; // optional; null means no targets
  targets: Nutrition | null;
  onboarded: boolean; // true once username, goal, gym_days, gym_time and diet are set
  is_demo: boolean;
}

export interface Nutrition { kcal: number; protein: number; carbs: number; fat: number; fibre: number }

// ---------- Workouts ----------
export type WorkoutStatus = "planned" | "completed" | "missed" | "moved" | "rested";
export interface Workout {
  id: string;
  date: string;
  time: string;
  title: string;
  duration_min: number;
  place: "gym" | "home";
  status: WorkoutStatus;
  exercises: WorkoutExercise[];
}
export interface WorkoutExercise {
  id: string;
  exercise_slug: string; // opens the exercise guide
  name: string;
  target_sets: number;
  target_reps: number | null; // null for timed exercises
  target_seconds: number | null; // null for counted exercises
  rest_seconds: number;
  sets: WorkoutSet[]; // what the user has logged
  last_time: WorkoutSet[]; // same exercise in the previous workout; may be empty
}
export interface WorkoutSet { set_number: number; reps: number | null; seconds: number | null; weight_kg: number | null }

// ---------- Food ----------
export interface Food { id: string; name: string; default_unit: Unit; units: { unit: Unit; grams: number }[]; per_100g: Nutrition }
export interface ParsedFood {
  food: Food;
  quantity: number;
  unit: Unit;
  grams: number;
  nutrition: Nutrition;
  alternatives: Food[]; // up to 3 other matches
}
export interface FoodEntry {
  id: string; date: string; meal: Meal;
  food_id: string; name: string;
  quantity: number; unit: Unit; grams: number;
  nutrition: Nutrition; // always an estimate
}
export interface FoodDay { date: string; entries: FoodEntry[]; totals: Nutrition; targets: Nutrition | null }

// ---------- Comeback Coach ----------
export type Reason = "illness_injury" | "no_time" | "low_energy" | "low_motivation" | "other";
export type CheckinState = "asked" | "clarifying" | "proposed" | "closed";
export type Choice = "start_now" | "move" | "rest";
export interface Speech { text: string; audio_url: string }
export interface PlanCard { title: string; duration_min: number; place: "gym" | "home"; date: string }
export interface Checkin {
  id: string;
  workout_id: string;
  state: CheckinState;
  bro: Speech; // the question, the follow-up question or the reply
  reason: Reason | null; // set once state is "proposed"
  safety: "none" | "rest" | "urgent" | "support";
  help_line: { label: string; phone: string } | null; // set for "urgent" and "support"
  before: PlanCard | null;
  after: PlanCard | null; // null when the plan is rest
  choices: { id: Choice; label: string; date: string | null }[];
  sankalp: string | null; // their promise, next to a new plan only
}

export interface Sankalp { promise: string; reason: Reason; plan: string; created_at: string }
export interface SankalpResult {
  sankalp: Sankalp | null; // null when it wasn't saved, for safety
  safety: "none" | "urgent" | "support" | "unsafe";
  bro: Speech;
  help_line: { label: string; phone: string } | null;
}

// ---------- Lessons and exercise guides ----------
export type Kind = "lessons" | "exercises";
export interface Video { id: string; title: string; channel: string }
export interface Content {
  kind: Kind; slug: string; lang: Lang;
  title: string; summary: string;
  sections: { heading: string; text: string }[];
  audio_url: string;
  read_minutes: number;
  video: Video | null; // a YouTube tutorial
  sources: { pmid: string; title: string; journal: string; year: string; url: string }[];
  read: boolean;
}
export interface ContentCard { slug: string; title: string; summary: string; read_minutes: number; read: boolean }

// ---------- Home and report ----------
export interface Home {
  date: string;
  greeting: string;
  workout: Workout | null; // today's workout
  food: { totals: Nutrition; targets: Nutrition | null };
  lesson: ContentCard | null;
  week: { completed: number; planned: number }; // planned counts workouts due so far
  missed: { workout_id: string; title: string; date: string } | null; // open the coach
  sankalp: string | null; // their promise
  nudge: { type: "protein_low"; text: string; foods: Food[] } | null;
}
export interface Report {
  from: string; to: string;
  workouts: { completed: number; planned: number };
  days: { date: string; workout: WorkoutStatus | null; kcal: number | null; protein: number | null }[];
  food: { days_logged: number; average: Nutrition | null; targets: Nutrition | null };
  reasons: { reason: Reason; count: number }[]; // last 28 days, highest first
  summary: string;
  suggestion: string;
  audio_url: string;
}

// ---------- Admin ----------
export type ContentStatus = "drafting" | "draft" | "translating" | "translated" | "recording" | "published";
export interface LocalText { title: string; summary: string; sections: { heading: string; text: string }[] }
export interface AdminSentence { text: string; pmids: string[]; support: number | null; note: string }
export interface AdminEnglish { title: string; summary: string; sections: { heading: string; sentences: AdminSentence[] }[] }
export interface AdminItem {
  kind: Kind; slug: string; status: ContentStatus; publish_date: string | null;
  english: AdminEnglish;
  translations: { hi: LocalText | null; bn: LocalText | null };
  warnings: string[];
  error: string | null; // why the last step failed
  video: Video | null;
}
export interface AgentStatus {
  date: string | null; ok: boolean; log: string[]; // the last run
  running: boolean; scheduled: boolean; youtube: boolean;
}
export interface Flagged { kind: "post" | "comment"; id: string; author: string; text: string; photos: Photo[]; reports: number; hidden: boolean }

// ---------- Community ----------
// "requested": you asked them. "asks_you": they asked you.
export type Relation = "me" | "none" | "requested" | "asks_you" | "friends";
export type Detail = "age" | "height" | "weight" | "goal" | "diet";
export type Audience = "friends" | "everyone";
export interface Person { handle: string; name: string; bio: string; relation: Relation }
export interface PersonPage extends Person {
  friends: number; posts: number; blocked: boolean;
  // Only what they chose to show; the rest is null. null for people who aren't friends.
  details: { age: number | null; height_cm: number | null; weight_kg: number | null; goal: Goal | null; diet: Diet | null } | null;
}
export interface MyProfile { profile: Person | null; show: Detail[] }
export interface HandleCheck { available: boolean; suggestions: string[] } // 3 free names when it's taken
export interface FriendRequests { received: Person[]; sent: Person[] }
export interface Photo { id: string; width: number; height: number } // the picture: GET /community/photos/{id}
export interface Post {
  id: string;
  kind: "progress" | "article";
  author: Person;
  title: string | null; // set for articles
  text: string;
  workout: { title: string; date: string; duration_min: number; sets: number } | null;
  photos: Photo[]; // up to 4
  audience: Audience;
  hidden: boolean; // reported by several people; only its author still sees it
  likes: number; liked: boolean; comments: number;
  created_at: string;
}
export interface Feed { posts: Post[]; next: string | null } // send next as ?before= for older posts
export interface Comment { id: string; author: Person; text: string; can_delete: boolean; created_at: string }

// ---------- Errors ----------
export type ErrorCode =
  | "invalid_request" | "unauthorized" | "not_found" | "nothing_published" | "wrong_state"
  | "audio_too_long" | "no_speech" | "no_food_found" | "daily_limit" | "ai_unavailable" | "handle_taken" | "too_many" | "photos_full"
  | "email_taken" | "wrong_login" | "google_failed" | "too_many_tries";
