import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en";
import nl from "./nl";

i18n.use(initReactI18next).init({
  resources: { nl: { translation: nl }, en: { translation: en } },
  lng: localStorage.getItem("lang") ?? "nl",
  fallbackLng: "nl",
  interpolation: { escapeValue: false },
});

export default i18n;
