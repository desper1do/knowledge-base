import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import TeamFooter from './TeamFooter.vue'
import SidebarStatus from './SidebarStatus.vue'
import ReportIssueButton from './ReportIssueButton.vue'
import CookieConsent from './CookieConsent.vue'
import ChatBot from './ChatBot.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout() {
    return h(DefaultTheme.Layout, null, {
      'nav-bar-content-after': () => h(ReportIssueButton),
      'sidebar-nav-before': () => h(SidebarStatus),
      
      'layout-bottom': () => [
        h(TeamFooter),
        h(CookieConsent),
        h(ChatBot),
      ]
    })
  }
}