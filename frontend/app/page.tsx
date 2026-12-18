
"use client";

import { useMemo, useState } from "react";

type Coach = {
  id: string;
  name: string;
  role?: string;
  category?: string;
  source?: string;
};

const coaches: Coach[] = [];

export default function Home() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");

  const categories = useMemo(
    () => ["All", ...new Set(coaches.map((coach) => coach.category).filter(Boolean) as string[])],
    []
  );

  const filteredCoaches = coaches.filter((coach) => {
    const matchesSearch = coach.name.toLowerCase().includes(search.toLowerCase());
    const matchesCategory = category === "All" || coach.category === category;

    return matchesSearch && matchesCategory;
  });

  return (
    <main className="min-h-screen bg-slate-950 text-white">
      <aside className="fixed hidden h-screen w-64 border-r border-slate-800 bg-slate-900 p-6 md:block">
        <div className="mb-10">
          <h1 className="text-2xl font-bold tracking-tight">
            Khel<span className="text-emerald-400">Pulse</span>
          </h1>
          <p className="mt-1 text-xs text-slate-400">Sports Compass</p>
        </div>

        <nav className="space-y-2">
          <div className="rounded-lg bg-emerald-500/10 px-4 py-3 font-medium text-emerald-400">
            Coaches
          </div>
          <div className="px-4 py-3 text-slate-400">Athletes</div>
          <div className="px-4 py-3 text-slate-400">Locations</div>
          <div className="px-4 py-3 text-slate-400">Analytics</div>
        </nav>

        <div className="absolute bottom-6 left-6 text-xs text-slate-500">
          Sports Intelligence Platform
        </div>
      </aside>

      <section className="md:ml-64">
        <header className="flex items-center justify-between border-b border-slate-800 px-6 py-5 md:px-10">
          <div>
            <p className="text-sm text-slate-400">Sports Intelligence</p>
            <h2 className="mt-1 text-xl font-semibold">Coaches Directory</h2>
          </div>
          <div className="rounded-full border border-slate-700 px-4 py-2 text-sm text-slate-300">
            India
          </div>
        </header>

        <div className="p-6 md:p-10">
          <div className="mb-8">
            <h1 className="text-3xl font-bold tracking-tight">
              Coaches Dashboard
            </h1>
            <p className="mt-2 text-slate-400">
              Explore and manage coach profiles collected from sports sources.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
              <p className="text-sm text-slate-400">Total Coaches</p>
              <p className="mt-3 text-3xl font-bold">{coaches.length}</p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
              <p className="text-sm text-slate-400">Coach Categories</p>
              <p className="mt-3 text-3xl font-bold">
                {categories.length - 1}
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
              <p className="text-sm text-slate-400">Filtered Results</p>
              <p className="mt-3 text-3xl font-bold">
                {filteredCoaches.length}
              </p>
            </div>
          </div>

          <div className="mt-10 rounded-2xl border border-slate-800 bg-slate-900 p-6">
            <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div>
                <h3 className="text-lg font-semibold">Coach Profiles</h3>
                <p className="mt-1 text-sm text-slate-400">
                  Search and filter the coach directory
                </p>
              </div>

              <div className="flex flex-col gap-3 sm:flex-row">
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search coach name..."
                  className="rounded-lg border border-slate-700 bg-slate-950 px-4 py-2 text-sm outline-none focus:border-emerald-400"
                />

                <select
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-4 py-2 text-sm outline-none focus:border-emerald-400"
                >
                  {categories.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="px-4 py-3 font-medium">Coach Name</th>
                    <th className="px-4 py-3 font-medium">Role</th>
                    <th className="px-4 py-3 font-medium">Category</th>
                    <th className="px-4 py-3 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCoaches.length === 0 ? (
                    <tr>
                      <td
                        colSpan={4}
                        className="px-4 py-16 text-center text-slate-500"
                      >
                        Coach records will appear here once we connect the API.
                      </td>
                    </tr>
                  ) : (
                    filteredCoaches.map((coach) => (
                      <tr
                        key={coach.id}
                        className="border-b border-slate-800 last:border-0 hover:bg-slate-800/50"
                      >
                        <td className="px-4 py-4 font-medium">{coach.name}</td>
                        <td className="px-4 py-4 text-slate-300">
                          {coach.role || "—"}
                        </td>
                        <td className="px-4 py-4 text-slate-300">
                          {coach.category || "—"}
                        </td>
                        <td className="px-4 py-4 text-slate-400">
                          {coach.source || "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
