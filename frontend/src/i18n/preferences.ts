import {createContext,useContext} from 'react'
import {ru} from './ru'
import {en} from './en'
import {de} from './de'
export const dictionaries={ru,en,de}
export type Lang=keyof typeof dictionaries
export const languages={ru:'Русский',en:'English',de:'Deutsch'}
export type Prefs={ui:Lang; learn:Lang; explain:Lang; large:boolean; contrast:boolean; calm:boolean}
export const defaults:Prefs={ui:'ru',learn:'ru',explain:'ru',large:false,contrast:false,calm:false}
export const Preferences=createContext(defaults)
export const usePrefs=()=>useContext(Preferences)
export function initial(learnerId='default'):Prefs{
  const result={...defaults}
  try{
    const saved=JSON.parse(localStorage.getItem(learnerId==='default'?'mt.preferences.v1':'mt.preferences.'+learnerId)||'{}')
    for(const k of ['ui','learn','explain'] as const)if(Object.hasOwn(languages,saved[k]))result[k]=saved[k]
    for(const k of ['large','contrast','calm'] as const)result[k]=saved[k]===true
  }catch{ /* Storage may be disabled. */ }
  return result
}
export function localDate(iso:string,lang:Lang){
  return new Intl.DateTimeFormat(dictionaries[lang].locale,{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(iso))
}
export function mathText(text:string,lang:Lang){
  const units=lang==='ru'?text.replaceAll('cm','см').replaceAll('km','км'):text.replaceAll('см','cm').replaceAll('км','km')
  return lang==='en'?units.replace(/(\d),(\d)/g,'$1.$2'):units
}
export const shell={
 ru:{today:'План на сегодня',start:'Начать урок',resume:'Продолжить',open:'Открыть план',progress:'Мои направления',empty:'После первой попытки здесь появятся твои результаты.',known:'Навыков в работе',quick:'Быстрый доступ',settings:'Настройки',ui:'Язык интерфейса',learn:'Язык заданий',explain:'Язык пояснений',large:'Крупный текст',contrast:'Повышенный контраст',calm:'Меньше движения',family:'Для родителей',later:'Управление моделями и родительский контроль появятся позже.',done:'Готово',welcome:'Время для открытий',continue:'Вернёмся к уроку',next:'Следующий шаг',steps:'Этапов',tutor:'Помощник',future:'Чат и голосовые функции пока недоступны.',langs:'Языки',appearance:'Внешний вид',all:'Все',out:'из',offline:'Не удалось загрузить план. Проверь подключение к приложению.',unavailable:'Перевод недоступен'},
 en:{today:'Today’s plan',start:'Start lesson',resume:'Continue',open:'View plan',progress:'My learning tracks',empty:'Your first attempt will start filling in this overview.',known:'Skills explored',quick:'Quick access',settings:'Settings',ui:'Interface language',learn:'Learning language',explain:'Explanation language',large:'Larger text',contrast:'Higher contrast',calm:'Reduce motion',family:'For parents',later:'Model management and parental controls are planned for a future release.',done:'Done',welcome:'Ready to explore?',continue:'Pick up where you left off',next:'Next up',steps:'Steps',tutor:'Tutor',future:'Chat and voice features are not available yet.',langs:'Languages',appearance:'Appearance',all:'All',out:'of',offline:'Couldn’t load the plan. Check the connection to the app.',unavailable:'Translation unavailable'},
 de:{today:'Dein Tagesplan',start:'Lektion starten',resume:'Fortsetzen',open:'Plan ansehen',progress:'Meine Lernbereiche',empty:'Nach der ersten Aufgabe siehst du hier deinen Fortschritt.',known:'Erkundete Fähigkeiten',quick:'Schnellzugriff',settings:'Einstellungen',ui:'Sprache der Oberfläche',learn:'Lernsprache',explain:'Sprache der Erklärungen',large:'Größere Schrift',contrast:'Höherer Kontrast',calm:'Weniger Bewegung',family:'Für Eltern',later:'Modellverwaltung und Kinderschutz werden später verfügbar sein.',done:'Fertig',welcome:'Bereit zum Entdecken?',continue:'Hier geht es weiter',next:'Nächster Schritt',steps:'Schritte',tutor:'Lernhilfe',future:'Chat und Sprachfunktionen sind noch nicht verfügbar.',langs:'Sprachen',appearance:'Darstellung',all:'Alle',out:'von',offline:'Der Plan konnte nicht geladen werden. Prüfe die Verbindung zur App.',unavailable:'Übersetzung nicht verfügbar'}
}

