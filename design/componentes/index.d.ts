import * as React from 'react';
export type IconName = 'trending-up'|'tag'|'eye'|'megaphone'|'layout-grid'|'message-circle-question'|'inbox'|'layout-dashboard'|'chart-column'|'clock'|'zap'|'message-circle'|'instagram'|'box'|'warehouse'|'truck'|'send'|'search'|'users'|'check'|'x'|'plus'|'chevron-left'|'chevron-right'|'chevron-down'|'arrow-right'|'play';
export type ModuleName = 'Analytics'|'Boost'|'Chat'|'Ops'|'Rival';
export type Tone = 'neutral'|'success'|'warning'|'danger';
export interface IconProps { name: IconName; size?: number }
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { /** primary: blanco sobre fondo oscuro; secondary: borde; deep: sobre blanco */ variant?: 'primary'|'secondary'|'deep'; size?: 'md'|'sm'; href?: string; icon?: IconName; block?: boolean }
export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { icon: IconName; /** Nombre accesible, obligatorio */ label: string; shape?: 'circle'|'square'; tone?: 'ghost'|'solid'; size?: number }
export interface PillProps { variant?: 'glass'|'included'|'dashed'|'violet'; icon?: IconName; children: React.ReactNode }
export interface StatusPillProps { tone?: Tone; children: React.ReactNode }
export interface TabsProps { items: { id: string; label: string; icon?: IconName }[]; value?: string; defaultValue?: string; onChange?: (id: string) => void; label?: string }
export interface ComparePanelProps { tool: string; title: string; rows: { before: string; after: string }[]; beforeLabel?: string; afterLabel?: string; result?: { client: string; text: string }; linkLabel?: string; href?: string }
export interface ResultCardProps { area: string; client: string; children: React.ReactNode }
export interface StatRowProps { items: { value: string; label: string }[] }
export interface ReplacedToolsProps { client: string; intro: string; tools: string[]; date?: string }
export interface ExampleCardProps { title: string; rows: { label: string; value: string; tone?: Tone }[]; tag?: string }
export interface FeatureRowProps { title: React.ReactNode; children: React.ReactNode; glow?: 'teal'|'indigo'|'violet'|'amber'|'pink'; reverse?: boolean; media: React.ReactNode }
export interface TestimonialProps { quote: string; author: string; poster?: string; onPlay?: () => void }
export interface ModuleCardProps { module: ModuleName; tagline: React.ReactNode; included?: boolean; onToggle?: () => void; features: { icon: IconName; name: string; text: string; extra?: string }[]; moreLabel?: string; href?: string }
export interface PlanBannerProps { title: string; summary: string; modules: ModuleName[]; onRemove?: (m: ModuleName) => void; perks: string[]; price: string; per?: string; note: string; cta?: string }
export interface CalloutProps { badge: string; title: string; children: React.ReactNode }
export interface FaqProps { items: { q: string; a: React.ReactNode }[]; defaultOpen?: number }
export interface AlertCardProps { logoSrc: string; title: string; hint: string; amount: string }
export interface NavBarProps { /** Logo para fondo claro */ logoSrc: string; links: { label: string; href?: string; menu?: boolean }[]; loginLabel?: string; cta?: string }
export interface FooterProps { /** Logo para fondo oscuro */ logoSrc: string; tagline: React.ReactNode; badge?: React.ReactNode; columns: { title: string; links: string[] }[]; legal: string; legalLinks: string[] }
export interface AuraSectionProps { children: React.ReactNode; className?: string }
