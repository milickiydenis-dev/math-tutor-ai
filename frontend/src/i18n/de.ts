import type { ru } from './ru'

export const de:typeof ru = {
  locale:'de-DE',home:'Start',navigation:'Navigation',welcome:'Willkommen',intro:'Entdecke eine neue Idee.',start:'Diagnose starten',heading:'Entdecken',back:'Start',soon:'Demnächst',
  status:['Verbinden…','Lokaler Betrieb','Verbindung unterbrochen'],
  sections:{lab:['Mathe-Labor','Modelle ausprobieren'],diagnostics:['Diagnose','Finde deinen Ausgangspunkt'],learning:['Lernen','Schritt für Schritt lernen'],practice:['Üben','Fähigkeiten vertiefen'],progress:['Mein Fortschritt','Fähigkeiten ansehen']},
  diagnostic:{
    title:'Wo möchtest du anfangen?',info:'Nimm dir Zeit. Hinweise und Pausen sind jederzeit möglich. Dein Tempo hat keinen Einfluss auf das Ergebnis.',
    level:'Startniveau',levels:['Leicht','Mittel','Anspruchsvoll'],limit:'Anzahl der Aufgaben',start:'Diagnose starten',next:'Antwort senden',
    pause:'Pause',resume:'Fortsetzen',paused:'Zeit für eine Pause',saved:'Deine Antworten sind gespeichert. Du kannst hier weitermachen.',
    hint:'Hinweis',question:'Aufgabe',of:'von',confidence:'Wie sicher bist du?',choices:['Keine Angabe','Unsicher','Ziemlich sicher','Sehr sicher'],
    complete:'Deine Antworten sind gespeichert',results:'Ergebnisse ansehen',more:'Neue Runde',exhausted:'Alle Aufgaben dieses Satzes sind erledigt.',
    coverage:'Fähigkeiten im Satz',remaining:'Neue Aufgaben übrig',loading:'Aufgabe wird geladen…',error:'Aktualisiere die Ansicht, um gespeicherte Antworten zu sehen.',refresh:'Aktualisieren'
  },
  map: {
    allEvidence:'Versuche insgesamt', reviewDate:'Wiederholung',
    profile: 'Mein Profil', strength: 'Stärken', possible_gap: 'Vielleicht wiederholen',
    insufficient: 'Zu wenig Daten', unseen: 'Noch nicht geprüft', outside: 'Nicht im Aufgabensatz', covered: 'Im Aufgabensatz',
    evidence: 'Aufgaben', hints: 'Mit Hinweis', independent: 'Selbstständig richtig',
    preliminary: 'Vorläufige Einschätzungen', high: 'Hohe Unsicherheit', moderate: 'Mittlere Unsicherheit',
    title: 'Wissenskarte',
    intro: 'Wähle einen Bereich. Jede Fähigkeit hat ihren eigenen Stand. „Keine Daten“ bedeutet, dass es noch keine Einschätzung gibt.',
    all: 'Alle Bereiche', grades: 'Klassenstufen anzeigen', ways: 'Lösungswege',
    grade: 'Klasse', needs: 'Hilfreiche Kenntnisse', none: 'Keine Vorkenntnisse nötig',
    loading: 'Karte wird geladen…', error: 'Die Karte konnte nicht geladen werden.',
    retry: 'Erneut versuchen', areas: 'Themen', skills: 'Fähigkeiten',
    states: { unknown: 'Keine Daten', learning: 'In Arbeit', practicing: 'In Übung',
      mastered: 'Beherrscht', review_required: 'Wiederholen' },
  },
}
