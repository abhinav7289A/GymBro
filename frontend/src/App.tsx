import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { getToken, setUnauthorizedHandler } from "./api/client";
import { queryClient, useMe } from "./api/queries";
import { Nav } from "./components/Nav";
import { ErrorState, OfflineBanner, PageLoading, SampleDataTag } from "./components/States";
import { useI18n } from "./i18n";
import Account from "./pages/Account";
import Coach from "./pages/Coach";
import Community, { PersonScreen, PostScreen } from "./pages/Community";
import Food from "./pages/Food";
import Home from "./pages/Home";
import Learn, { ContentPage } from "./pages/Learn";
import Onboarding from "./pages/Onboarding";
import Progress from "./pages/Progress";
import Sankalp from "./pages/Sankalp";
import Settings from "./pages/Settings";
import Welcome from "./pages/Welcome";
import Workout from "./pages/Workout";

const Admin = lazy(() => import("./pages/Admin"));
const BroPreview = import.meta.env.DEV ? lazy(() => import("./pages/BroPreview")) : null;

const NEXT = "gymbro.next";
const sessionStore = {
  set: (path: string) => { try { sessionStorage.setItem(NEXT, path); } catch { /* storage blocked */ } },
  take: () => { try { const p = sessionStorage.getItem(NEXT); sessionStorage.removeItem(NEXT); return p; } catch { return null; } },
};

/** Home, or the shared post that brought someone here. */
function Landing() {
  const [next, setNext] = useState<string | null>(null);
  useEffect(() => {
    const path = sessionStore.take();
    if (path) setNext(path);
  }, []);
  return next ? <Navigate to={next} replace /> : <Home />;
}

/** Needs a session; sends people who haven't finished setup to onboarding. */
function RequireSession({ children }: { children: ReactNode }) {
  const location = useLocation();
  const { lang, setLang } = useI18n();
  const me = useMe();

  useEffect(() => {
    if (me.data && me.data.lang !== lang) setLang(me.data.lang);
  }, [me.data, lang, setLang]);

  const shared = location.pathname.startsWith("/community/post/");
  const signedOut = !getToken();
  // A shared link still opens its post after someone new has signed up.
  useEffect(() => {
    if (signedOut && shared) sessionStore.set(location.pathname);
  }, [signedOut, shared, location.pathname]);

  if (signedOut) return <Navigate to="/welcome" replace />;
  if (me.isPending) return <main className="page"><PageLoading /></main>;
  if (me.isError) return <main className="page"><ErrorState error={me.error} onRetry={() => void me.refetch()} /></main>;
  if (!me.data.onboarded && location.pathname !== "/onboarding") return <Navigate to="/onboarding" replace />;
  return <>{children}</>;
}

function WithNav() {
  const me = useMe();
  return (
    <div className="with-nav">
      <OfflineBanner />
      {me.data?.is_demo && (
        <div className="topstrip"><SampleDataTag /></div>
      )}
      <Outlet />
      <Nav />
    </div>
  );
}

export default function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();

  useEffect(() => {
    window.scrollTo(0, 0); // braces matter: new Chrome returns a promise, which React would take for a cleanup
  }, [pathname]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.clear();
      navigate("/welcome", { replace: true });
    });
  }, [navigate]);

  return (
    <div className="app">
      <Routes>
        <Route path="/welcome" element={<Welcome />} />
        <Route path="/account" element={<Account />} />
        <Route path="/admin" element={<Suspense fallback={null}><Admin /></Suspense>} />
        <Route path="/onboarding" element={<RequireSession><Onboarding /></RequireSession>} />

        {/* No navigation: the Coach and an active workout */}
        <Route path="/coach/:workoutId" element={<RequireSession><Coach /></RequireSession>} />
        <Route path="/sankalp" element={<RequireSession><Sankalp /></RequireSession>} />
        <Route path="/workout/:id" element={<RequireSession><Workout /></RequireSession>} />

        <Route element={<RequireSession><WithNav /></RequireSession>}>
          <Route path="/" element={<Landing />} />
          <Route path="/food" element={<Food />} />
          <Route path="/learn" element={<Learn />} />
          <Route path="/learn/:kind/:slug" element={<ContentPage />} />
          <Route path="/community" element={<Community />} />
          <Route path="/community/post/:id" element={<PostScreen />} />
          <Route path="/community/:handle" element={<PersonScreen />} />
          <Route path="/progress" element={<Progress />} />
          <Route path="/settings" element={<Settings />} />
        </Route>

        {BroPreview && (
          <Route path="/dev/bro" element={<Suspense fallback={null}><BroPreview /></Suspense>} />
        )}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
