import { useI18n } from '../i18n';
import { Icon } from './Icon';

/** Switches the whole interface between English (LTR) and Arabic (RTL). */
export function LanguageToggle({ compact = false }: { compact?: boolean }) {
  const { lang, setLang, t } = useI18n();
  const next = lang === 'ar' ? 'en' : 'ar';
  return <button type="button" className={`language-toggle ${compact ? 'language-toggle--compact' : ''}`} onClick={() => setLang(next)}
    aria-label={t('language.switchTo')} title={t('language.switchTo')}>
    <Icon name="globe" size={16} />
    <span lang={next} dir={next === 'ar' ? 'rtl' : 'ltr'}>{next === 'ar' ? 'العربية' : 'English'}</span>
  </button>;
}
