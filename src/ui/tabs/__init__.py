"""Tkinter tab mixins package for the fallback desktop mode."""

from src.ui.tabs.api_tab import ApiTabMixin
from src.ui.tabs.chat_tab import ChatTabMixin
from src.ui.tabs.competitor_tab import CompetitorTabMixin
from src.ui.tabs.crm_tab import CRMTabMixin
from src.ui.tabs.dashboard_tab import DashboardTabMixin
from src.ui.tabs.domain_tab import DomainTabMixin
from src.ui.tabs.mail_tab import MailTabMixin
from src.ui.tabs.no_email_tab import NoEmailTabMixin
from src.ui.tabs.rankings_tab import RankingsTabMixin
from src.ui.tabs.scrape_tab import ScrapeTabMixin
from src.ui.tabs.template_tab import TemplateTabMixin
from src.ui.tabs.traffic_tab import TrafficTabMixin

__all__ = [
    "ApiTabMixin",
    "CRMTabMixin",
    "ChatTabMixin",
    "CompetitorTabMixin",
    "DashboardTabMixin",
    "DomainTabMixin",
    "MailTabMixin",
    "NoEmailTabMixin",
    "RankingsTabMixin",
    "ScrapeTabMixin",
    "TemplateTabMixin",
    "TrafficTabMixin",
]
