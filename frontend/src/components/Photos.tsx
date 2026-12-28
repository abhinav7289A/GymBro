// Photos in posts. Each one needs the sign-in token, so <img> can't load it by itself.

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Photo } from "../api/types";

export function Photos({ photos, alt, full = false, admin }: { photos: Photo[]; alt: string; full?: boolean; admin?: string }) {
  if (photos.length === 0) return null;
  return (
    <div className={`photos ${full || photos.length === 1 ? "" : "photos--grid"}`}>
      {photos.map((p) => <OnePhoto key={p.id} photo={p} alt={alt} admin={admin} />)}
    </div>
  );
}

function OnePhoto({ photo: p, alt, admin }: { photo: Photo; alt: string; admin?: string }) {
  const box = useRef<HTMLSpanElement>(null);
  const [near, setNear] = useState(false);
  const [url, setUrl] = useState("");
  const blob = useQuery({ queryKey: ["photo", p.id], queryFn: () => api.community.photo(p.id, admin), enabled: near, staleTime: Infinity }).data;

  useEffect(() => {  // load it only when it's about to be seen
    const watch = new IntersectionObserver((seen) => { if (seen.some((s) => s.isIntersecting)) setNear(true); }, { rootMargin: "400px" });
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    if (!blob) return;
    const made = URL.createObjectURL(blob);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [blob]);

  return (
    <span ref={box} className="photo" style={{ aspectRatio: `${p.width} / ${p.height}` }}>
      {url && <img src={url} alt={alt} />}
    </span>
  );
}
