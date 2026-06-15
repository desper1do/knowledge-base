import { defineConfig } from 'vitepress'
import fs from 'fs'
import path from 'path'
import matter from 'gray-matter' // npm install gray-matter


interface SidebarItem {
  text: string
  link?: string
  items?: SidebarItem[]
}

// Папки, которые всегда должны быть первыми
const PRIORITY_FIRST = ['О базе знаний']

function generateSidebarFromDir(dirPath: string, baseUrl = ''): SidebarItem[] {
  const entries = fs.readdirSync(dirPath, { withFileTypes: true })
    .filter(entry => {
      const name = entry.name
      
      if (name.startsWith('.') || name.startsWith('_')) return false
      
      const isIgnored = ['drafts', 'public', '.vitepress', 'index.md', 'node_modules', 'privacy.md'].includes(name.toLowerCase())
      if (isIgnored) return false

      if (entry.isFile() && !name.endsWith('.md')) return false

      return true
    })
    .sort((a, b) => {
      const nameA = a.name.replace(/^\d+-/, '')
      const nameB = b.name.replace(/^\d+-/, '')

      // приоритетные папки сначала
      const indexA = PRIORITY_FIRST.indexOf(nameA)
      const indexB = PRIORITY_FIRST.indexOf(nameB)
      if (indexA !== -1 || indexB !== -1) {
        return (indexA !== -1 ? indexA : 999) - (indexB !== -1 ? indexB : 999)
      }

      // остальные сортируем по цифрам в начале
      const numA = parseInt(a.name.match(/^\d+/)?.[0] || '999')
      const numB = parseInt(b.name.match(/^\d+/)?.[0] || '999')
      return numA - numB
    })

  return entries.map(entry => {
    const entryPath = path.join(dirPath, entry.name)
    const urlPath = `${baseUrl}/${encodeURIComponent(entry.name)}`

    if (entry.isDirectory()) {
      return {
        text: entry.name.replace(/^\d+-/, ''),   // название без цифр
        items: generateSidebarFromDir(entryPath, urlPath), // рекурсивно
        collapsed: true // <--- папка сворачиваемая по умолчанию
      } as SidebarItem
    } else if (entry.isFile() && entry.name.endsWith('.md')) {
      const fallback = entry.name.replace(/^\d+-/, '').replace(/\.md$/, '')

      const raw = fs.readFileSync(entryPath, 'utf-8')

      // 1) Пробуем вытащить title из frontmatter (очень лёгкий парсинг)
      const fm = raw.match(/^---\s*[\s\S]*?\s*---\s*/m)?.[0] ?? ''
      const titleFromFm =
        fm.match(/^\s*title:\s*["']?(.+?)["']?\s*$/m)?.[1]?.trim()

      // 2) Если title нет — берём первый H1 (# ...)
      const body = raw.replace(/^---\s*[\s\S]*?\s*---\s*/m, '')
      const titleFromH1 = body.match(/^#\s+(.+)\s*$/m)?.[1]?.trim()

      return {
        text: titleFromFm || titleFromH1 || fallback,
        link: urlPath.replace(/\.md$/, '')
      } as SidebarItem
    }

        return null
      }).filter(Boolean) as SidebarItem[]
    }

// В themeConfig.sidebar вызываем:
sidebar: generateSidebarFromDir(path.resolve(__dirname, '../../students'))
// https://vitepress.dev/reference/site-config
export default defineConfig({
  // Включаем получение даты из Git
  lastUpdated: true,

  srcExclude: ['drafts/**', '**/_*.md'],
  ignoreDeadLinks: false,

  title: "Проектный практикум | Студентам",
  description: "База знаний для студентов",
  lang: 'ru-RU',
  cleanUrls: true, // Красивые ссылки без .html

  // --- Яндекс.Метрика ---
  head: [
    [
      'script',
      {},
      `(function(m,e,t,r,i,k,a){
        m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};
        m[i].l=1*new Date();
        for (var j = 0; j < document.scripts.length; j++) {
          if (document.scripts[j].src === r) { return; }
        }
        k=e.createElement(t);
        a=e.getElementsByTagName(t)[0];
        k.async=1;
        k.src=r;
        a.parentNode.insertBefore(k,a);
      })(window, document,'script','https://mc.yandex.ru/metrika/tag.js?id=106767557', 'ym');

      ym(106767557, 'init', {
        ssr: true,
        webvisor: true,
        clickmap: true,
        ecommerce: "dataLayer",
        referrer: document.referrer,
        url: location.href,
        accurateTrackBounce: true,
        trackLinks: true
      });`
    ],
    [
      'noscript',
      {},
      `<div><img src="https://mc.yandex.ru/watch/106767557" style="position:absolute; left:-9999px;" alt="" /></div>`
    ]
  ],

  // --- Настройка Markdown ---
  markdown: {
    container: {
      tipLabel: 'СОВЕТ',
      warningLabel: 'ВНИМАНИЕ',
      dangerLabel: 'ОПАСНО',
      infoLabel: 'ИНФОРМАЦИЯ',
      noteLabel: 'ЗАМЕТКА'
    },
    config(md) {
      const defaultImage = md.renderer.rules.image
      md.renderer.rules.image = (tokens, idx, options, env, self) => {
        const token = tokens[idx]
        const src = token.attrGet('src')
        if (src && !src.startsWith('/') && !src.startsWith('http')) {
          token.attrSet('src', '/' + src)
        }
        if (defaultImage) {
          return defaultImage(tokens, idx, options, env, self)
        }
        return self.renderToken(tokens, idx, options)
      }
    }
  },

  themeConfig: {
    siteTitle: 'Проектный Практикум',

    sidebarMenuLabel: 'Меню',

    darkModeSwitchLabel: 'Оформление',

    lightModeSwitchTitle: 'Переключить на светлую тему',
    darkModeSwitchTitle: 'Переключить на тёмную тему',

    outline: {
      label: 'На этой странице',
      level: 'deep' // (Опционально) показывать заголовки h2-h6
    },

    returnToTopLabel: 'Вернуться наверх',

    // --- Настройка страницы 404 на русском ---
    notFound: {
      title: 'Страница не найдена',
      quote: 'Похоже, мы не можем найти то, что вы ищете. Возможно, ссылка устарела или была удалена.',
      linkLabel: 'Вернуться на главную',
      linkText: 'Вернуться на главную'
    },

    nav: [
      { text: 'Главная', link: '/' },
      { text: 'Гайды', link: '/О%20базе%20знаний/0-intro' }
    ],

    search: {
      provider: 'local',
      options: {
        _render(src, env, md) {
          if (env.frontmatter?.search === false || env.frontmatter?.draft === true) {
            return ''
          }
          return md.render(src)
        },
        translations: {
          button: { buttonText: 'Поиск', buttonAriaLabel: 'Поиск' },
          modal: {
            displayDetails: 'Отобразить подробности',
            resetButtonTitle: 'Сбросить',
            backButtonTitle: 'Закрыть',
            noResultsText: 'Ничего не найдено',
            footer: {
              selectText: 'выбрать',
              navigateText: 'перемещаться'
            }
          }
        }
      }
    },
    sidebar: generateSidebarFromDir(path.resolve(__dirname, '../../students')),
    

    socialLinks: [
      { icon: 'telegram', link: 'https://t.me/urfu_project' } 
    ],

    docFooter: {
      prev: 'Предыдущая страница',
      next: 'Следующая страница'
    },

    // --- Настройка отображения даты обновления ---
    lastUpdated: {
      text: 'Дата обновления',
      formatOptions: {
        dateStyle: 'long', // Выведет: 20 октября 2023 г.
        // timeStyle: 'short' // Если нужно время (14:30), раскомментируйте
      }
    }
  }
})