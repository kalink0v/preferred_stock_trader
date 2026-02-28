"use client";

import { apiGet } from "@/lib/apiClient";
import { useEffect, useState } from "react";

type ApiTestResponse = {
  message: string;
  timestamp: string;
};

export default function Home() {
  const [message, setMessage] = useState("Loading backend message...");
  const [timestamp, setTimestamp] = useState("");

  useEffect(() => {
    const fetchBackendMessage = async () => {
      try {
        const data = await apiGet<ApiTestResponse>("/api/test");
        setMessage(data.message);
        setTimestamp(data.timestamp);
      } catch {
        setMessage("Could not reach backend API.");
      }
    };

    fetchBackendMessage();
  }, []);

  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <div className="space-y-4 text-center">
        <h1 className="text-4xl font-bold tracking-tight sm:text-6xl">Home</h1>
        <p className="text-lg text-slate-700 dark:text-slate-300">{message}</p>
        {timestamp ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Timestamp: {timestamp}
          </p>
        ) : null}
      </div>
    </main>
  );
}
