// Netlify Serverless Function: Live & Today's Football Matchday Feed
// Fetches real-time scores across International & Top Club competitions.
// Any optional API keys (e.g. process.env.FOOTBALL_DATA_API_KEY) stay strictly server-side.

const LEAGUES = [
  { code: "fifa.world", label: "World Cup", intl: true },
  { code: "fifa.friendly", label: "International Friendly", intl: true },
  { code: "uefa.nations", label: "UEFA Nations League", intl: true },
  { code: "uefa.champions", label: "Champions League", intl: false },
  { code: "eng.1", label: "Premier League", intl: false },
  { code: "esp.1", label: "La Liga", intl: false },
  { code: "ita.1", label: "Serie A", intl: false },
];

async function fetchLeague(league) {
  const url = `https://site.api.espn.com/apis/site/v2/sports/soccer/${league.code}/scoreboard`;
  try {
    const res = await fetch(url, {
      headers: { "User-Agent": "MatchChanceLab/1.0" },
      signal: AbortSignal.timeout(5500),
    });
    if (!res.ok) return [];
    const json = await res.json();
    const events = json.events || [];
    return events.map((ev) => {
      const comp = (ev.competitions && ev.competitions[0]) || {};
      const teams = comp.competitors || [];
      const home = teams.find((t) => t.homeAway === "home") || teams[0] || {};
      const away = teams.find((t) => t.homeAway === "away") || teams[1] || {};
      const st = ev.status || {};
      const type = st.type || {};
      const state = type.state || "pre"; // 'in', 'pre', 'post'
      const rawClock = st.displayClock || "0'";
      const minMatch = String(rawClock).match(/\d+/);
      const minute = state === "post" ? 90 : state === "pre" ? 0 : (minMatch ? Math.min(90, parseInt(minMatch[0], 10)) : 45);
      return {
        id: ev.id,
        league: league.label,
        isInternational: league.intl,
        state, // 'in' | 'pre' | 'post'
        statusText: type.shortDetail || type.description || "Scheduled",
        minute,
        date: ev.date || "",
        home: (home.team && (home.team.shortDisplayName || home.team.displayName)) || "Home",
        away: (away.team && (away.team.shortDisplayName || away.team.displayName)) || "Away",
        homeScore: parseInt(home.score || "0", 10) || 0,
        awayScore: parseInt(away.score || "0", 10) || 0,
      };
    });
  } catch (_) {
    return [];
  }
}

export async function handler() {
  const results = await Promise.all(LEAGUES.map(fetchLeague));
  const all = results.flat();

  // Sort: Live ('in') first, then Upcoming ('pre'), then Finished ('post')
  const order = { in: 0, pre: 1, post: 2 };
  all.sort((a, b) => (order[a.state] ?? 3) - (order[b.state] ?? 3) || a.date.localeCompare(b.date));

  return {
    statusCode: 200,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "public, max-age=60",
      "Access-Control-Allow-Origin": "*",
    },
    body: JSON.stringify({
      updated_at: new Date().toISOString(),
      count: all.length,
      live_count: all.filter((m) => m.state === "in").length,
      matches: all.slice(0, 36),
    }),
  };
}
