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
  const res = await fetch(url, {
    headers: { "User-Agent": "MatchChanceLab/1.0" },
    signal: AbortSignal.timeout(6000),
  });
  if (!res.ok) return null;
  return await res.json();
}

function parseLeaders(cats, nameMatch) {
  const cat = (cats || []).find((c) => {
    const nm = String(c.name || c.displayName || "").toLowerCase();
    return nameMatch.some((m) => nm.includes(m));
  });
  if (!cat || !Array.isArray(cat.leaders)) return [];
  return cat.leaders.slice(0, 12).map((l, i) => ({
    rank: i + 1,
    player: (l.athlete && (l.athlete.displayName || l.athlete.shortName)) || "Player",
    team: (l.team && (l.team.shortDisplayName || l.team.displayName)) || (l.athlete && l.athlete.team && l.athlete.team.shortDisplayName) || "Club",
    value: Number(l.value ?? l.displayValue ?? 0),
    display: l.displayValue || String(l.value ?? 0),
  }));
}

export async function handler(event) {
  const code = (event.queryStringParameters && event.queryStringParameters.league) || "eng.1";
  const safeCode = VALID_LEAGUES[code] ? code : "eng.1";
  const leagueName = VALID_LEAGUES[safeCode];

  try {
    // Try ESPN v2 leaders endpoint
    const url = `https://site.api.espn.com/apis/site/v2/sports/soccer/${safeCode}/leaders`;
    const json = await fetchJson(url);
    let cats = (json && (json.leaders || json.categories)) || [];

    // Fallback to v2 core-style stats endpoint if needed
    if (!cats.length) {
      const alt = await fetchJson(`https://site.api.espn.com/apis/v2/sports/soccer/${safeCode}/leaders`);
      cats = (alt && (alt.leaders || alt.categories)) || [];
    }

    const scorers = parseLeaders(cats, ["goal", "score"]);
    const assists = parseLeaders(cats, ["assist"]);

    return {
      statusCode: 200,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "public, max-age=300",
        "Access-Control-Allow-Origin": "*",
      },
      body: JSON.stringify({
        code: safeCode,
        league: leagueName,
        updated_at: new Date().toISOString(),
        scorers,
        assists,
      }),
    };
  } catch (err) {
    return {
      statusCode: 200,
      headers: { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*" },
      body: JSON.stringify({ code: safeCode, league: leagueName, updated_at: new Date().toISOString(), scorers: [], assists: [] }),
    };
  }
}
