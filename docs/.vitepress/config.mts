import { defineConfig } from 'vitepress'
import fs from 'fs'
import path from 'path'

interface SidebarItem {
  text: string
  link?: string
  items?: SidebarItem[]
}

function generateSidebarFromDir(dirPath: string, baseUrl = ''): SidebarItem[] {
  const entries = fs.readdirSync(dirPath, { withFileTypes: true })
    .filter(entry => {
      const name = entry.name
      if (name.startsWith('.') || name.startsWith('_')) return false
      const isIgnored = ['drafts', 'public', '.vitepress', 'index.md', 'node_modules'].includes(name.toLowerCase())
      if (isIgnored) return false
      if (entry.isFile() && !name.endsWith('.md')) return false
      return true
    })
    .sort((a, b) => {
      const numA = parseInt(a.name.match(/^\d+/)?.[0] || '999')
      const numB = parseInt(b.name.match(/^\d+/)?.[0] || '999')
      return numA - numB
    })

  return entries.map(entry => {
    const entryPath = path.join(dirPath, entry.name)
    const urlPath = `${baseUrl}/${encodeURIComponent(entry.name)}`

    if (entry.isDirectory()) {
      return {
        text: entry.name.replace(/^\d+-/, ''),
        items: generateSidebarFromDir(entryPath, urlPath),
        collapsed: true
      } as SidebarItem
    } else if (entry.isFile() && entry.name.endsWith('.md')) {
      const fallback = entry.name.replace(/^\d+-/, '').replace(/\.md$/, '')
      const raw = fs.readFileSync(entryPath, 'utf-8')
      const fm = raw.match(/^---\s*[\s\S]*?\s*---\s*/m)?.[0] ?? ''
      const titleFromFm = fm.match(/^\s*title:\s*["']?(.+?)["']?\s*$/m)?.[1]?.trim()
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

export default defineConfig({
  lastUpdated: true,
  srcExclude: ['drafts/**', '**/_*.md'],
  ignoreDeadLinks: true,

  title: "Knowledge Base",
  description: "База знаний с поиском на основе RAG",
  lang: 'ru-RU',
  cleanUrls: true,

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
    siteTitle: 'Knowledge Base',

    sidebarMenuLabel: 'Меню',
    darkModeSwitchLabel: 'Оформление',
    lightModeSwitchTitle: 'Светлая тема',
    darkModeSwitchTitle: 'Тёмная тема',
    returnToTopLabel: 'Вернуться наверх',

    outline: {
      label: 'На этой странице',
      level: 'deep'
    },

    notFound: {
      title: 'Страница не найдена',
      quote: 'Похоже, мы не можем найти то, что вы ищете.',
      linkLabel: 'Вернуться на главную',
      linkText: 'Вернуться на главную'
    },

    nav: [
      { text: 'Главная', link: '/' }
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

    sidebar: generateSidebarFromDir(path.resolve(__dirname, '../../docs')),

    docFooter: {
      prev: 'Предыдущая страница',
      next: 'Следующая страница'
    },

    lastUpdated: {
      text: 'Дата обновления',
      formatOptions: {
        dateStyle: 'long'
      }
    }
  }
})
