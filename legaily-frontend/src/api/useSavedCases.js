import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { api } from "./client";

const pathFor = (id) => `/api/cases/saved/${encodeURIComponent(id)}`;

/** The signed-in user's saved cases, newest first. Changes show at once and
 * are undone, with a message in `error`, if the server refuses them. */
export const useSavedCases = () => {
  const userId = useAuth().user?.uid;
  const [saved, setSaved] = useState([]);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    if (!userId) {
      setSaved([]);
      return;
    }
    const { data } = await api.get("/api/cases/saved");
    setSaved(data || []);
  }, [userId]);

  useEffect(() => {
    reload().catch(() => setError("Could not load your saved cases."));
  }, [reload]);

  const find = (id) => saved.find((c) => c.case_id === id);

  const save = async (result) => {
    const entry = {
      case_id: result.case_id,
      case_title: result.case_title || "",
      court: result.court || "",
      date: result.date || "",
      url: result.url || "",
      // Offline cases have no judgment to open later, so keep their summary.
      description: result.source === "local" ? result.description || "" : "",
    };
    setError("");
    setSaved((prev) => [{ ...entry, source: result.source, note: "" }, ...prev]);
    try {
      await api.post("/api/cases/saved", entry);
    } catch {
      setSaved((prev) => prev.filter((c) => c.case_id !== entry.case_id));
      setError("That case could not be saved. Please try again.");
    }
  };

  const remove = async (id) => {
    const before = saved;
    setError("");
    setSaved((prev) => prev.filter((c) => c.case_id !== id));
    try {
      await api.delete(pathFor(id));
    } catch {
      setSaved(before);
      setError("That case could not be removed. Please try again.");
    }
  };

  /** Rejects on failure, so the editor can keep the text the user typed. */
  const saveNote = async (id, note) => {
    await api.patch(pathFor(id), { note });
    setSaved((prev) => prev.map((c) => (c.case_id === id ? { ...c, note } : c)));
  };

  return { saved, find, save, remove, saveNote, error };
};
