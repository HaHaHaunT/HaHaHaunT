# Визуальная система

Графит, шалфейный зелёный, светлые нейтральные поверхности. Векторные карточки используют одну палитру из `config/theme.json`. Текст — системный Segoe UI / Noto Sans / Arial, без внешних шрифтов. Карточки не содержат JavaScript, внешних ресурсов или интерактивных псевдокнопок.

Оригинальный арт баннера создан встроенным imagegen. Финальный ресурс: `assets/banner/atmosphere.jpg`. Цвета аватара использованы только как ориентир; сам аватар не менялся. Текст, границы и светлая/тёмная адаптация добавлены в `scripts/render_static.py`.

## Промпт иллюстрации

> Original premium anime illustration for a developer GitHub profile banner. Extremely wide horizontal composition, no text or logos. Dark charcoal graphite #0D1117 and muted sage greens #8BBF9F, #527664, cinematic soft illumination, refined restrained palette, quiet elegant mood. Rightmost 40%: close-up portrait of an original adult anime woman with long flowing sage green hair, amber eyes, understated black high collar, three-quarter angle looking left; delicate hand-drawn anime linework, soft shadow, slight warm light in eye. Hair flows toward center. Leftmost 55% mostly empty near-black graphite negative space for typography, very subtle forest-green atmospheric glow, completely smooth fade. Restrained technical hairline geometry and faint distant particles. Avoid neon, cyberpunk clutter, rainbow colors, bright green, widgets, interface mockups and excessive glow. Absolutely no typography.

## Адаптивность

Для каждого компонента есть четыре версии: desktop/mobile × dark/light. `<picture>` выбирает крупную компактную композицию до порога `layout.mobile_breakpoint` из `config/theme.json`. Порог учитывает боковую колонку GitHub: на узком десктопе README тоже нуждается в более крупной типографике. Мобильная версия меняет переносы и сетку, а не просто уменьшает десктопную картинку. Fallback — светлая SVG с собственным фоном и контрастным текстом, читаемая в обеих темах.
