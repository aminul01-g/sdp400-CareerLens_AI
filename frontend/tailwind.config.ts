import type { Config } from "tailwindcss";

export default {
	darkMode: ["class"],
	content: [
		"./pages/**/*.{ts,tsx}",
		"./components/**/*.{ts,tsx}",
		"./app/**/*.{ts,tsx}",
		"./src/**/*.{ts,tsx}",
	],
	prefix: "",
	theme: {
		container: {
			center: true,
			padding: {
				DEFAULT: '1rem',
				sm: '1.5rem',
				lg: '2rem'
			},
			screens: {
				'2xl': '1400px'
			}
		},
		fontFamily: {
			sans: ['var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif']
		},
		boxShadow: {
			soft: 'var(--shadow-soft)',
			medium: 'var(--shadow-medium)',
			strong: 'var(--shadow-strong)',
			glow: 'var(--shadow-glow)'
		},
		backgroundImage: {
			'gradient-primary': 'var(--gradient-primary)',
			'gradient-hero': 'var(--gradient-hero)',
			'gradient-card': 'var(--gradient-card)'
		},
		extend: {
			colors: {
				border: 'hsl(var(--border))',
				input: 'hsl(var(--input))',
				ring: 'hsl(var(--ring))',
				background: 'hsl(var(--background))',
				foreground: 'hsl(var(--foreground))',
				primary: {
					DEFAULT: 'hsl(var(--primary))',
					foreground: 'hsl(var(--primary-foreground))',
					glow: 'hsl(var(--primary-glow))'
				},
				secondary: {
					DEFAULT: 'hsl(var(--secondary))',
					foreground: 'hsl(var(--secondary-foreground))'
				},
				destructive: {
					DEFAULT: 'hsl(var(--destructive))',
					foreground: 'hsl(var(--destructive-foreground))',
					// The surface colour: what a destructive *fill* is painted
					// with, which is not the same colour as destructive *text*.
					// See the note in app/globals.css.
					surface: 'hsl(var(--destructive-surface))'
				},
				muted: {
					DEFAULT: 'hsl(var(--muted))',
					foreground: 'hsl(var(--muted-foreground))'
				},
				accent: {
					DEFAULT: 'hsl(var(--accent))',
					foreground: 'hsl(var(--accent-foreground))'
				},
				success: {
					DEFAULT: 'hsl(var(--success))',
					foreground: 'hsl(var(--success-foreground))'
				},
				warning: {
					DEFAULT: 'hsl(var(--warning))',
					foreground: 'hsl(var(--warning-foreground))'
				},
				popover: {
					DEFAULT: 'hsl(var(--popover))',
					foreground: 'hsl(var(--popover-foreground))'
				},
				card: {
					DEFAULT: 'hsl(var(--card))',
					foreground: 'hsl(var(--card-foreground))'
				},
				// Fixed navy for surfaces that stay navy in both themes (the
				// footer, the closing call-to-action). Unlike `primary`, these
				// do not flip in the dark theme, so white text on them keeps
				// its contrast either way.
				navy: {
					DEFAULT: '#1e40af',
					deep: '#14265c',
					ink: '#0d1b42'
				},
				sidebar: {
					DEFAULT: 'hsl(var(--sidebar-background))',
					foreground: 'hsl(var(--sidebar-foreground))',
					primary: 'hsl(var(--sidebar-primary))',
					'primary-foreground': 'hsl(var(--sidebar-primary-foreground))',
					accent: 'hsl(var(--sidebar-accent))',
					'accent-foreground': 'hsl(var(--sidebar-accent-foreground))',
					border: 'hsl(var(--sidebar-border))',
					ring: 'hsl(var(--sidebar-ring))'
				}
			},
			borderRadius: {
				lg: 'var(--radius)',
				md: 'calc(var(--radius) - 2px)',
				sm: 'calc(var(--radius) - 4px)'
			}
		}
	},
	// `tailwindcss-animate` was removed with the unused shadcn components that
	// were its only consumers. The `animate-*` utilities it provided are shadcn
	// component-internal styling, and this project styles motion with the
	// `transition-*` and `animate-pulse` utilities directly.
	plugins: [],
} satisfies Config;
