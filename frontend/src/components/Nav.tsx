// Bottom bar on phones (Home, Food, raised microphone, Learn, Community). From 1024px, a left
// sidebar that also has Progress; on phones, Home links to it.

import { NavLink, useNavigate } from "react-router-dom";
import { BarChart3, BookOpen, House, Mic, Users, Utensils } from "lucide-react";
import { useI18n } from "../i18n";

export function Nav() {
  const { t } = useI18n();
  const navigate = useNavigate();
  return (
    <nav className="nav" aria-label={t("nav.main")}>
      <NavLink to="/" end>
        <House size={22} aria-hidden="true" />
        <span>{t("nav.home")}</span>
      </NavLink>
      <NavLink to="/food">
        <Utensils size={22} aria-hidden="true" />
        <span>{t("nav.food")}</span>
      </NavLink>
      <button
        type="button"
        className="nav-mic"
        aria-label={t("nav.speak")}
        onClick={() => navigate("/food?listen=1")}
      >
        <Mic size={26} aria-hidden="true" />
        <span className="nav-mic-label">{t("nav.speak")}</span>
      </button>
      <NavLink to="/learn">
        <BookOpen size={22} aria-hidden="true" />
        <span>{t("nav.learn")}</span>
      </NavLink>
      <NavLink to="/community">
        <Users size={22} aria-hidden="true" />
        <span>{t("nav.community")}</span>
      </NavLink>
      <NavLink to="/progress" className="nav-wide">
        <BarChart3 size={22} aria-hidden="true" />
        <span>{t("nav.progress")}</span>
      </NavLink>
    </nav>
  );
}
