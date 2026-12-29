// Netlify Serverless Function: Live Global Football League Standings & Telemetry
// Supports Premier League, La Liga, Serie A, Bundesliga, Ligue 1, and UEFA Champions League.

const VALID_LEAGUES = {
  "eng.1": "Premier League",
  "esp.1": "La Liga",
  "ita.1": "Serie A",
  "ger.1": "Bundesliga",
  "fra.1": "Ligue 1",
  "uefa.champions": "UEFA Champions League",
};

function statVal(stats, name) {
  const s = (stats || []).find((x) => x.name === name || x.type === name);
  return s ? Number(s.value ?? s.displayValue ?? 0) : 0;
}

export async function handler(event) {
  const code = (event.queryStringParameters && event.queryStringParameters.league) || "eng.1";
  const safeCode = VALID_LEAGUES[code] ? code : "eng.1";
  const leagueName = VALID_LEAGUES[safeCode];

  try {
    const url = `https://site.api.espn.com/apis/v2/sports/soccer/${safeCode}/standings`;
    const res = await fetch(url, {
      headers: { "User-Agent": "MatchChanceLab/1.0" },
      signal: AbortSignal.timeout(6000),
    });
    if (!res.ok) {
      return { statusCode: 502, body: JSON.stringify({ error: "Upstream standings unavailable" }) };
    }
    const json = await res.json();
    const children = json.children || [];
    const entries = (children[0] && children[0].standings && children[0].standings.entries) || [];

    const table = entries.map((e, idx) => {
      const t = e.team || {};
      const st = e.stats || [];
      const played = statVal(st, "gamesPlayed");
      const wins = statVal(st, "wins");
      const draws = statVal(st, "ties");
      const losses = statVal(st, "losses");
      const gf = statVal(st, "pointsFor");
      const ga = statVal(st, "pointsAgainst");
      const gd = statVal(st, "pointDifferential") || (gf - ga);
      const pts = statVal(st, "points");
      const rank = statVal(st, "rank") || idx + 1;
      const ppg = played > 0 ? +(pts / played).toFixed(2) : 0;
      return {
        rank,
        team: t.shortDisplayName || t.displayName || "Club",
        abbr: t.abbreviation || "",
        played,
        wins,
        draws,
        losses,
        gf,
        ga,
        gd,
        pts,
        ppg,
        note: (e.note && e.note.description) || "",
      };
    });

    table.sort((a, b) => a.rank - b.rank || b.pts - a.pts || b.gd - a.gd);

    const totalMatches = Math.max(1, table.reduce((s, r) => s + r.played, 0) / 2);
    const totalGoals = table.reduce((s, r) => s + r.gf, 0);
    const bestAttack = [...table].sort((a, b) => b.gf - a.gf)[0] || null;
    const bestDefense = [...table].filter((r) => r.played > 0).sort((a, b) => a.ga - b.ga)[0] || null;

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
        season: (json.children && json.children[0] && json.children[0].standings && json.children[0].standings.seasonDisplayName) || "Current Season",
        updated_at: new Date().toISOString(),
        summary: {
          leader: table[0] ? `${table[0].team} (${table[0].pts} pts)` : "N/A",
          best_attack: bestAttack ? `${bestAttack.team} (${bestAttack.gf} GF)` : "N/A",
          best_defense: bestDefense ? `${bestDefense.team} (${bestDefense.ga} GA)` : "N/A",
          goals_per_match: +(totalGoals / totalMatches).toFixed(2),
        },
        table,
      }),
    };
  } catch (err) {
    return {
      statusCode: 500,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ error: "Failed to load league standings" }),
    };
  }
}
