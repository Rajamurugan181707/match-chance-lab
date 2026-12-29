// Netlify Serverless Function: Live League Top Scorers & Assist Leaders (Golden Boot Hub)

const VALID_LEAGUES = {
  "eng.1": "Premier League",
  "esp.1": "La Liga",
  "ita.1": "Serie A",
  "ger.1": "Bundesliga",
  "fra.1": "Ligue 1",
  "uefa.champions": "UEFA Champions League",
};

async function fetchJson(url) {
  try {
    const safeUrl = String(url).replace(/^http:\/\//, "https://");
    const res = await fetch(safeUrl, {
      headers: { "User-Agent": "MatchChanceLab/1.0" },
      signal: AbortSignal.timeout(5500),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch (_) {
    return null;
  }
}

async function resolveTopLeaders(category) {
  if (!category || !Array.isArray(category.leaders)) return [];
  const top = category.leaders.slice(0, 8);
  const resolved = await Promise.all(
    top.map(async (item, idx) => {
      const [ath, tm] = await Promise.all([
        item.athlete && item.athlete.$ref ? fetchJson(item.athlete.$ref) : null,
        item.team && item.team.$ref ? fetchJson(item.team.$ref) : null,
      ]);
      return {
        rank: idx + 1,
        player: (ath && (ath.displayName || ath.shortName || ath.fullName)) || "Player",
        team: (tm && (tm.shortDisplayName || tm.displayName || tm.name)) || "Club",
        value: Number(item.value ?? 0),
        display: String(Math.round(Number(item.value ?? 0))),
      };
    })
  );
  return resolved;
}

export async function handler(event) {
  const code = (event.queryStringParameters && event.queryStringParameters.league) || "eng.1";
  const safeCode = VALID_LEAGUES[code] ? code : "eng.1";
  const leagueName = VALID_LEAGUES[safeCode];

  const now = new Date();
  const seasonYear = now.getUTCMonth() >= 6 ? now.getUTCFullYear() : now.getUTCFullYear() - 1;

  try {
    let json = await fetchJson(`https://sports.core.api.espn.com/v2/sports/soccer/leagues/${safeCode}/seasons/${seasonYear}/types/1/leaders`);
    if (!json || !json.categories) {
      json = await fetchJson(`https://sports.core.api.espn.com/v2/sports/soccer/leagues/${safeCode}/seasons/${seasonYear - 1}/types/1/leaders`);
    }
    const cats = (json && json.categories) || [];
    const goalsCat = cats.find((c) => c.name === "goalsLeaders") || cats.find((c) => String(c.name || "").toLowerCase().includes("goal"));
    const assistsCat = cats.find((c) => c.name === "assistsLeaders") || cats.find((c) => String(c.name || "").toLowerCase().includes("assist"));

    const [scorers, assists] = await Promise.all([
      resolveTopLeaders(goalsCat),
      resolveTopLeaders(assistsCat),
    ]);

    return {
      statusCode: 200,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "public, max-age=600",
        "Access-Control-Allow-Origin": "*",
      },
      body: JSON.stringify({
        code: safeCode,
        league: leagueName,
        season: `${seasonYear}-${String(seasonYear + 1).slice(-2)}`,
        updated_at: new Date().toISOString(),
        scorers,
        assists,
      }),
    };
  } catch (_) {
    return {
      statusCode: 200,
      headers: { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*" },
      body: JSON.stringify({ code: safeCode, league: leagueName, updated_at: new Date().toISOString(), scorers: [], assists: [] }),
    };
  }
}
