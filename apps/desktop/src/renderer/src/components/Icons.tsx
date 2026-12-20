import { useId } from 'react';
import type { AppToolName } from '../types';

interface IconProps {
  size?: number;
  className?: string;
}

export function ArsiDeskLogo({ size = 24 }: { size?: number }) {
  const gradientId = useId();
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 51.718 51.719"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <radialGradient
          id={gradientId}
          gradientUnits="userSpaceOnUse"
          cx="0"
          cy="0"
          r="1"
          gradientTransform="matrix(20.59 45.701 -45.701 20.59 24.608 24.608)"
        >
          <stop offset="0" stopColor="#E6EEFF" />
          <stop offset="1" stopColor="#CFD8FF" />
        </radialGradient>
      </defs>
      <g transform="translate(1 1)">
        <path
          d="M37.414257 0C44.209591 0 49.718273 5.5086851 49.718273 12.304017C49.718273 12.304017 49.718273 37.414257 49.718273 37.414257C49.718273 44.209591 44.209591 49.718273 37.414257 49.718273C37.414257 49.718273 12.304017 49.718273 12.304017 49.718273C5.5086851 49.718273 0 44.209591 0 37.414257C0 37.414257 0 12.304017 0 12.304017C0 5.5086851 5.5086851 0 12.304017 0C12.304017 0 37.414257 0 37.414257 0Z"
          fill={`url(#${gradientId})`}
          strokeWidth="2"
          stroke="#FFFFFF"
        />
        <path
          d="M2.6388421 13.559541C4.4267182 10.283219 10.067415 11.485093 12.180807 9.2905741C15.412548 5.9347801 15.527205 0 21.220478 0C25.446857 0 27.653292 1.6321678 31.38788 5.0220537C35.122475 8.4119406 36.15884 9.8922567 36.15884 13.559545C36.158836 17.22683 39.690659 14.116818 32.771252 17.68214C29.440416 19.398392 23.272316 18.829823 21.220482 19.585762C14.550903 22.042931 23.103823 33.3964 13.185217 33.898617C3.2179093 34.403301 1.3240952 32.28191 0.62999439 27.87215C0.12221909 24.646156 -1.1819901 20.561298 2.6388421 13.559541Z"
          fill="#00A6FF"
          fillRule="evenodd"
          transform="matrix(1 0 0 1 5.524 8.035)"
        />
        <path
          d="M2.6387901 13.559315C4.4266357 10.283047 10.06723 11.4849 12.180576 9.2904205C15.412258 5.9346809 15.526917 0 21.220081 0C25.446384 0 25.877213 0.62774658 29.77317 4.0175753C33.669136 7.4074039 36.145527 9.0186996 36.803925 13.559319C37.462322 18.099934 39.689915 14.116581 32.770622 17.681843C29.439865 19.398067 23.271889 18.829508 21.220085 19.585436C14.550629 22.042562 23.10339 33.39584 13.184967 33.898052C3.2178497 34.402725 1.32407 32.281372 0.62998199 27.871685C0.12221527 24.645741 -1.1819687 20.560953 2.6387901 13.559315Z"
          fill="#8000FF"
          fillRule="evenodd"
          transform="matrix(-1 0 0 1 44.588 8.035)"
        />
      </g>
    </svg>
  );
}
export function ArsiDeskborder({size = 222.429, size2 = 193.957}: { size?: number, size2?: number}) {
  return (
  //  <?xml version="1.0" encoding="utf-8"?>
<svg width={size} height={size2} viewBox="0 0 222.429 193.957" fill="none" xmlns="http://www.w3.org/2000/svg">
  <g transform="translate(2 2)">
    <path d="M14.755403 75.819725C24.752537 57.499798 56.293186 64.2202 68.110466 51.949314C86.181137 33.185001 86.822243 0 118.65688 0C142.28922 0 154.62675 9.1264534 175.50916 28.081388C196.39159 47.036327 202.18658 55.313683 202.18657 75.81974C202.18654 96.325798 221.93515 78.935806 183.24445 98.871704C164.61967 108.46833 130.12997 105.28911 118.6569 109.51604C81.363144 123.25557 129.18782 186.73979 73.726738 189.54799C17.993332 192.36998 7.4038405 180.508 3.5226903 155.85031C0.68340182 137.8118 -6.6092415 114.97084 14.755403 75.819725Z" fill="none" strokeWidth="4" stroke="#BDBDBD" transform="scale(1 1)" />
    <path d="M14.755051 75.818161C24.751953 57.498615 56.29187 64.21888 68.108871 51.948246C86.179092 33.184319 86.820221 0 118.65409 0C142.28587 0 144.6949 3.510102 166.47952 22.464645C188.26416 41.419189 202.11113 50.428898 205.79263 75.818184C209.47412 101.20746 221.92992 78.934181 183.24005 98.869667C164.61581 108.46609 130.12697 105.28694 118.65411 109.51378C81.361221 123.25303 129.18478 186.73595 73.725006 189.5441C17.99292 192.36603 7.4036713 180.50427 3.5225983 155.84712C0.68338013 137.80896 -6.6090851 114.96848 14.755051 75.818161Z" fill="none" strokeWidth="4" stroke="#BDBDBD" transform="matrix(-1 0 0 1 218.429 0)" />
  </g>
</svg> 
  )
}
export function ArsiDeskLogolight({ size = 17 }: { size?: number }) {
  const height = Number(((size * 13.742) / 17).toFixed(3));
  return (
<svg width={size} height={height} viewBox="0 0 25 21.742" fill="none" xmlns="http://www.w3.org/2000/svg">
  <g>
    <path d="M1.6888105 8.6782503C2.8330195 6.5813699 6.4429631 7.3505807 7.7954946 5.9460673C9.8637495 3.7983222 9.9371271 0 13.580719 0C16.285526 0 17.697603 1.0446047 20.087673 3.2141676C22.477743 5.3837314 23.141003 6.3311486 23.141001 8.6782522C23.140997 11.025355 25.4013 9.0349131 20.973005 11.316757C18.84133 12.415176 14.893857 12.051286 13.580722 12.535096C9.312314 14.10771 14.786025 21.37405 8.4382982 21.695475C2.0594034 22.018478 0.84739697 20.660765 0.40318495 17.838472C0.078217864 15.773801 -0.75645214 13.159448 1.6888105 8.6782503Z" fill="#FFFFFF" fillRule="evenodd" fillOpacity="0.557" transform="scale(1 1)" />
    <path d="M1.6887684 8.6776743C2.8329525 6.5809331 6.4428101 7.3500924 7.7953072 5.9456725C9.863512 3.79807 9.9368906 0 13.580394 0C16.285137 0 16.560858 0.4017444 19.054188 2.5711634C21.54752 4.7405815 23.132357 5.7717776 23.553717 8.6776762C23.975079 11.583575 25.400688 9.0343142 20.97249 11.316007C18.840879 12.414352 14.893505 12.050487 13.580397 12.534265C9.312089 14.106774 14.78567 21.372631 8.4380951 21.694035C2.0593548 22.017017 0.84737778 20.659393 0.40317535 17.83729C0.078216553 15.772754 -0.75643349 13.158574 1.6887684 8.6776743Z" fill="#FFFFFF" fillRule="evenodd" transform="matrix(-1 0 0 1 25 0)" />
  </g>
</svg>
  );
}

export function IconDesktop({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <rect x="2" y="2.75" width="12" height="8.5" rx="1.25" stroke="currentColor" strokeWidth="1.3" />
      <path d="M5.75 13.5H10.25M8 11.25V13.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

export function IconCloud({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path
        d="M4.75 12.25H11.5C12.88 12.25 14 11.13 14 9.75C14 8.48 13.05 7.43 11.82 7.27C11.44 5.27 9.68 3.75 7.56 3.75C5.18 3.75 3.25 5.68 3.25 8.06C3.25 8.21 3.26 8.36 3.28 8.5C2.54 8.81 2 9.54 2 10.4C2 11.42 2.83 12.25 3.85 12.25H4.75Z"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconSearch({ size = 15, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="7" cy="7" r="4.75" stroke="currentColor" strokeWidth="1.4" />
      <path d="M10.75 10.75L13.75 13.75" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconCompose({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path
        d="M9.5 2.5H4C3.17 2.5 2.5 3.17 2.5 4V12C2.5 12.83 3.17 13.5 4 13.5H12C12.83 13.5 13.5 12.83 13.5 12V6.5"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
      <path
        d="M7.5 8.5L13.25 2.75M13.25 2.75H10.5M13.25 2.75V5.5"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconNewTask({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M8 3.25V12.75M3.25 8H12.75" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconHistory({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.35" />
      <path d="M8 4.75V8.25L10.25 9.5" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconTraces({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="4.25" cy="3.75" r="1.5" stroke="currentColor" strokeWidth="1.3" />
      <circle cx="11.75" cy="5.25" r="1.5" stroke="currentColor" strokeWidth="1.3" />
      <circle cx="4.25" cy="12.25" r="1.5" stroke="currentColor" strokeWidth="1.3" />
      <path d="M4.25 5.25V10.75M5.75 3.75H8.5C9.33 3.75 10 4.42 10 5.25V5.25H10.25" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

export function IconSettings({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="8" cy="8" r="2.1" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="M8 2.25V3.5M8 12.5V13.75M2.25 8H3.5M12.5 8H13.75M3.93 3.93L4.82 4.82M11.18 11.18L12.07 12.07M12.07 3.93L11.18 4.82M4.82 11.18L3.93 12.07"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function IconChevronDown({ size = 12, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M4.25 6.25L8 10L11.75 6.25" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconChevronRight({ size = 12, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M6.25 4.25L10 8L6.25 11.75" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconArrowRight({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M3.5 8H12.5M9 4.5L12.5 8L9 11.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconArrowUp({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M8 12.5V3.5M4.5 7L8 3.5L11.5 7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconArrowLeft({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M12.5 8H3.5M7 4.5L3.5 8L7 11.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconDocument({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path
        d="M4.25 2.5H9.5L12.25 5.25V13.5H4.25V2.5Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path d="M6.25 8H10.25M6.25 10.5H8.75" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

export function IconCopy({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <rect x="5.5" y="5.5" width="7.5" height="7.5" rx="1.2" stroke="currentColor" strokeWidth="1.3" />
      <path d="M10.5 3.5H4.25C3.56 3.5 3 4.06 3 4.75V10.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

export function IconDownload({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M8 2.75V10.25M5.25 7.5L8 10.25L10.75 7.5" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M3 12.75H13" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" />
    </svg>
  );
}

export function IconCheck({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M3.5 8.5L6.5 11.5L12.5 4.75" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconPlus({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M8 3.25V12.75M3.25 8H12.75" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconTrash({ size = 12, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M3 4.5H13M6 4.5V3.25C6 2.84 6.34 2.5 6.75 2.5H9.25C9.66 2.5 10 2.84 10 3.25V4.5M5 4.5V12.5C5 13.05 5.45 13.5 6 13.5H10C10.55 13.5 11 13.05 11 12.5V4.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconMic({ size = 13, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <rect x="6" y="2.25" width="4" height="7" rx="2" stroke="currentColor" strokeWidth="1.35" />
      <path d="M3.75 7.5C3.75 9.85 5.65 11.75 8 11.75C10.35 11.75 12.25 9.85 12.25 7.5" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" />
      <path d="M8 11.75V13.75M6 13.75H10" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" />
    </svg>
  );
}

export function IconOpenAI({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 50 50" fill="currentColor" className={className} aria-hidden="true">
      <path d="M45.403,25.562c-0.506-1.89-1.518-3.553-2.906-4.862c1.134-2.665,0.963-5.724-0.487-8.237	c-1.391-2.408-3.636-4.131-6.322-4.851c-1.891-0.506-3.839-0.462-5.669,0.088C28.276,5.382,25.562,4,22.647,4	c-4.906,0-9.021,3.416-10.116,7.991c-0.01,0.001-0.019-0.003-0.029-0.002c-2.902,0.36-5.404,2.019-6.865,4.549	c-1.391,2.408-1.76,5.214-1.04,7.9c0.507,1.891,1.519,3.556,2.909,4.865c-1.134,2.666-0.97,5.714,0.484,8.234	c1.391,2.408,3.636,4.131,6.322,4.851c0.896,0.24,1.807,0.359,2.711,0.359c1.003,0,1.995-0.161,2.957-0.45	C21.722,44.619,24.425,46,27.353,46c4.911,0,9.028-3.422,10.12-8.003c2.88-0.35,5.431-2.006,6.891-4.535	C45.754,31.054,46.123,28.248,45.403,25.562z M35.17,9.543c2.171,0.581,3.984,1.974,5.107,3.919c1.049,1.817,1.243,4,0.569,5.967	c-0.099-0.062-0.193-0.131-0.294-0.19l-9.169-5.294c-0.312-0.179-0.698-0.177-1.01,0.006l-10.198,6.041l-0.052-4.607l8.663-5.001	C30.733,9.26,33,8.963,35.17,9.543z M29.737,22.195l0.062,5.504l-4.736,2.805l-4.799-2.699l-0.062-5.504l4.736-2.805L29.737,22.195z M14.235,14.412C14.235,9.773,18.009,6,22.647,6c2.109,0,4.092,0.916,5.458,2.488C28,8.544,27.891,8.591,27.787,8.651l-9.17,5.294	c-0.312,0.181-0.504,0.517-0.5,0.877l0.133,11.851l-4.015-2.258V14.412z M6.528,23.921c-0.581-2.17-0.282-4.438,0.841-6.383	c1.06-1.836,2.823-3.074,4.884-3.474c-0.004,0.116-0.018,0.23-0.018,0.348V25c0,0.361,0.195,0.694,0.51,0.872l10.329,5.81	L19.11,34.03l-8.662-5.002C8.502,27.905,7.11,26.092,6.528,23.921z M14.83,40.457c-2.171-0.581-3.984-1.974-5.107-3.919	c-1.053-1.824-1.249-4.001-0.573-5.97c0.101,0.063,0.196,0.133,0.299,0.193l9.169,5.294c0.154,0.089,0.327,0.134,0.5,0.134	c0.177,0,0.353-0.047,0.51-0.14l10.198-6.041l0.052,4.607l-8.663,5.001C19.269,40.741,17.001,41.04,14.83,40.457z M35.765,35.588	c0,4.639-3.773,8.412-8.412,8.412c-2.119,0-4.094-0.919-5.459-2.494c0.105-0.056,0.216-0.098,0.32-0.158l9.17-5.294	c0.312-0.181,0.504-0.517,0.5-0.877L31.75,23.327l4.015,2.258V35.588z M42.631,32.462c-1.056,1.83-2.84,3.086-4.884,3.483	c0.004-0.12,0.018-0.237,0.018-0.357V25c0-0.361-0.195-0.694-0.51-0.872l-10.329-5.81l3.964-2.348l8.662,5.002	c1.946,1.123,3.338,2.937,3.92,5.107C44.053,28.249,43.754,30.517,42.631,32.462z" />
    </svg>
  );
}

export function IconGemini({ size = 14, className }: IconProps) {
  const gradId = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={gradId} x1="3.906" x2="45.428" y1="3.906" y2="45.428" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ca5df5" />
          <stop offset=".036" stopColor="#c05ff4" />
          <stop offset=".293" stopColor="#806cea" />
          <stop offset=".528" stopColor="#4d77e3" />
          <stop offset=".731" stopColor="#297fdd" />
          <stop offset=".895" stopColor="#1283da" />
          <stop offset="1" stopColor="#0a85d9" />
        </linearGradient>
      </defs>
      <path
        fill={`url(#${gradId})`}
        d="M46.117,23.081l-0.995-0.04H45.12C34.243,22.613,25.387,13.757,24.959,2.88l-0.04-0.996	C24.9,1.39,24.494,1,24,1s-0.9,0.39-0.919,0.883l-0.04,0.996c-0.429,10.877-9.285,19.733-20.163,20.162l-0.995,0.04	C1.39,23.1,1,23.506,1,24s0.39,0.9,0.884,0.919l0.995,0.039c10.877,0.43,19.733,9.286,20.162,20.163l0.04,0.996	C23.1,46.61,23.506,47,24,47s0.9-0.39,0.919-0.883l0.04-0.996c0.429-10.877,9.285-19.733,20.162-20.163l0.995-0.039	C46.61,24.9,47,24.494,47,24S46.61,23.1,46.117,23.081z"
      />
    </svg>
  );
}

export function IconGroq({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <rect width="48" height="48" rx="6" fill="#F54200" />
      <path d="M27.2 6.5L13.5 26.8H23.2L20.8 41.5L34.5 21.2H24.8L27.2 6.5Z" fill="#FFFFFF" />
    </svg>
  );
}

export function IconAnthropic({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <rect width="48" height="48" rx="8" fill="#D97757" />
      <path
        d="M27.4 12H32.2L40.5 36H35.5L33.8 30.8H25.8L24.1 36H19.1L27.4 12ZM27.1 26.8H32.5L29.8 18.2L27.1 26.8ZM15.2 12H20L12.5 36H7.5L15.2 12Z"
        fill="#FFFFFF"
      />
    </svg>
  );
}

export function IconOpenRouter({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <rect width="48" height="48" rx="8" fill="#09090A" />
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M20.5 11H24.5C32.2 11 37.8 16.2 37.8 23.6C37.8 27.6 36.1 30.9 33.4 33.1L40.5 39.2C41.4 40 40.8 41.5 39.6 41.5H31.8C31.1 41.5 30.4 41.2 29.9 40.7L24.6 35.8H20.5C12.5 35.8 7 30.4 7 23.4C7 16.4 12.5 11 20.5 11ZM20.5 17.5C16.9 17.5 14.3 19.9 14.3 23.4C14.3 26.9 16.9 29.3 20.5 29.3H24.2C27.8 29.3 30.4 26.9 30.4 23.4C30.4 19.9 27.8 17.5 24.2 17.5H20.5Z"
        fill="#D4FF00"
      />
    </svg>
  );
}

export function IconNvidia({ size = 14, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true">
      <rect width="48" height="48" rx="8" fill="#76B900" />
      <path
        d="M14 34V14H19.4L28.6 26.2V14H34V34H28.6L19.4 21.8V34H14Z"
        fill="#FFFFFF"
      />
    </svg>
  );
}

export function ProviderIcon({
  provider,
  size = 14,
  className,
}: {
  provider: string;
  size?: number;
  className?: string;
}) {
  const key = provider.toLowerCase();
  if (key === 'openai') return <IconOpenAI size={size} className={className} />;
  if (key === 'groq') return <IconGroq size={size} className={className} />;
  if (key === 'anthropic') return <IconAnthropic size={size} className={className} />;
  if (key === 'openrouter') return <IconOpenRouter size={size} className={className} />;
  if (key === 'nvidia') return <IconNvidia size={size} className={className} />;
  return <IconGemini size={size} className={className} />;
}

export function AppToolBadge({ app }: { app: AppToolName }) {
  const gradId = useId();

  if (app === 'PowerPoint') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path
          fill="#e53935"
          d="M43.998,24c0-11.046-8.953-20-19.998-20S4.001,12.954,4.001,24s8.954,20,19.998,20 S43.998,35.046,43.998,24z"
        />
        <path
          fill="#ff9800"
          d="M24.002,4C35.047,4,44,12.954,44,24c0,3.674-0.993,7.116-2.722,10.075l0.325-0.72 c1.979-4.394-1.238-9.367-6.057-9.364l-7.959,0.006c-1.979,0.002-3.584-1.603-3.584-3.581v-7.974c0-4.822-4.979-8.035-9.372-6.049 l-0.64,0.29C16.935,4.977,20.354,4,24.002,4z"
        />
        <path
          fill="#b71c1c"
          d="M6.453,23h10.094C18.454,23,20,24.546,20,26.453v10.094C20,38.454,18.454,40,16.547,40H6.453 C4.546,40,3,38.454,3,36.547V26.453C3,24.546,4.546,23,6.453,23z"
        />
        <path
          fill="#fff"
          d="M10.369,33.167v3.176H8.173V26.59h3.392c1.214,0,2.139,0.265,2.773,0.796 c0.639,0.53,0.959,1.317,0.959,2.36c0,1.075-0.358,1.913-1.074,2.516c-0.711,0.603-1.668,0.904-2.869,0.904H10.369z M10.369,28.277 v3.203h0.918c0.544,0,0.963-0.142,1.257-0.428c0.294-0.286,0.442-0.696,0.442-1.231c0-0.494-0.145-0.875-0.435-1.143 c-0.286-0.267-0.696-0.401-1.23-0.401H10.369z"
        />
      </svg>
    );
  }

  if (app === 'Excel') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <rect width="16" height="9" x="28" y="15" fill="#21a366" />
        <path fill="#185c37" d="M44,24H12v16c0,1.105,0.895,2,2,2h28c1.105,0,2-0.895,2-2V24z" />
        <rect width="16" height="9" x="28" y="24" fill="#107c42" />
        <rect width="16" height="9" x="12" y="15" fill="#3fa071" />
        <path fill="#33c481" d="M42,6H28v9h16V8C44,6.895,43.105,6,42,6z" />
        <path fill="#21a366" d="M14,6h14v9H12V8C12,6.895,12.895,6,14,6z" />
        <path d="M22.319,13H12v24h10.319C24.352,37,26,35.352,26,33.319V16.681C26,14.648,24.352,13,22.319,13z" opacity=".05" />
        <path d="M22.213,36H12V13.333h10.213c1.724,0,3.121,1.397,3.121,3.121v16.425 C25.333,34.603,23.936,36,22.213,36z" opacity=".07" />
        <path d="M22.106,35H12V13.667h10.106c1.414,0,2.56,1.146,2.56,2.56V32.44C24.667,33.854,23.52,35,22.106,35z" opacity=".09" />
        <linearGradient id={gradId} x1="4.725" x2="23.055" y1="14.725" y2="33.055" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#18884f" />
          <stop offset="1" stopColor="#0b6731" />
        </linearGradient>
        <path fill={`url(#${gradId})`} d="M22,34H6c-1.105,0-2-0.895-2-2V16c0-1.105,0.895-2,2-2h16c1.105,0,2,0.895,2,2v16 C24,33.105,23.105,34,22,34z" />
        <path fill="#fff" d="M9.807,19h2.386l1.936,3.754L16.175,19h2.229l-3.071,5l3.141,5h-2.351l-2.11-3.93L11.912,29H9.526 l3.193-5.018L9.807,19z" />
      </svg>
    );
  }

  if (app === 'Word') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path fill="#283593" d="M9,33.595l14.911-18.706L41,26v13.306C41,41.346,39.346,43,37.306,43H15.332 C11.835,43,9,40.164,9,36.667C9,36.667,9,33.595,9,33.595z" />
        <linearGradient id={gradId} x1="9" x2="33.506" y1="364.445" y2="364.445" gradientTransform="translate(0 -339.89)" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#66c0ff" />
          <stop offset=".26" stopColor="#0094f0" />
        </linearGradient>
        <path fill={`url(#${gradId})`} d="M9,20.208c0-2.624,2.126-4.75,4.749-4.75h21.857L41,12.778v13.527 C41,28.346,39.346,30,37.306,30H15.332C11.835,30,9,32.836,9,36.333L9,20.208L9,20.208z" />
        <path fill="#1e88e5" fillOpacity=".6" d="M9,20.208c0-2.624,2.126-4.75,4.749-4.75h21.857L41,12.778v13.527 C41,28.346,39.346,30,37.306,30H15.332C11.835,30,9,32.836,9,36.333L9,20.208L9,20.208z" />
        <path fill="#00e5ff" d="M9,10.333C9,6.836,11.835,4,15.332,4h21.975C39.346,4,41,5.654,41,7.694v5.611 C41,15.346,39.346,17,37.306,17H15.332C11.835,17,9,19.836,9,23.333C9,23.333,9,10.333,9,10.333z" />
        <path fill="#1565c0" d="M7.5,23h10c1.933,0,3.5,1.567,3.5,3.5v10c0,1.933-1.567,3.5-3.5,3.5h-10C5.567,40,4,38.433,4,36.5 v-10C4,24.567,5.567,23,7.5,23z" />
        <path fill="#fff" d="M18.327,26.643l-2.092,9.713l-2.501,0.002L12.5,30.529l-1.293,5.829H8.683l-2.01-9.713h2.062 l1.24,6.41l1.232-6.41h2.528l1.291,6.41l1.21-6.41L18.327,26.643L18.327,26.643z" />
      </svg>
    );
  }

  if (app === 'Outlook') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path fill="#40c4ff" d="M31.323,8.502L7.075,23.872l-2.085-3.29v-2.835c0-1.032,0.523-1.994,1.389-2.556l14.095-9.146 c2.147-1.393,4.914-1.394,7.061-0.001L31.323,8.502z" />
        <path fill="#1976d2" d="M27.317,5.911c0.073,0.043,0.145,0.088,0.217,0.135l11,7.136L11.259,30.47l-4.185-6.603 l20.017-12.713C28.988,9.95,29.071,7.241,27.317,5.911z" />
        <path fill="#0d47a1" d="M22.142,33.771L11.26,30.47l23.136-14.666c1.949-1.235,1.944-4.08-0.009-5.308l-0.104-0.065 l0.3,0.186l7.041,4.568c0.866,0.562,1.389,1.524,1.389,2.556v2.744L22.142,33.771z" />
        <path fill="#29b6f6" d="M20.886,43h15.523c3.646,0,6.602-2.956,6.602-6.602V17.797c0,1.077-0.554,2.079-1.466,2.652 l-23.09,14.498c-1.246,0.782-2.001,2.15-2.001,3.62C16.454,41.016,18.438,43,20.886,43z" />
        <radialGradient id={gradId} cx="-509.142" cy="-26.522" r=".07" gradientTransform="matrix(-170.8609 259.7254 674.0181 443.4041 -69097.734 144024.688)" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#49deff" />
          <stop offset=".724" stopColor="#29c3ff" />
        </radialGradient>
        <path fill={`url(#${gradId})`} d="M27.198,42.999H11.589c-3.646,0-6.602-2.956-6.602-6.602V17.783 c0,1.076,0.552,2.076,1.461,2.649l23.067,14.543c1.263,0.796,2.029,2.185,2.029,3.678C31.544,41.053,29.598,42.999,27.198,42.999z" />
        <path fill="#80d8ff" d="M27.198,42.999H11.589c-3.646,0-6.602-2.956-6.602-6.602V17.783 c0,1.076,0.552,2.076,1.461,2.649l23.067,14.543c1.263,0.796,2.029,2.185,2.029,3.678C31.544,41.053,29.598,42.999,27.198,42.999z" />
        <path fill="#fff" d="M11.282,36.236c-1.398,0-2.545-0.437-3.442-1.312c-0.897-0.874-1.346-2.015-1.346-3.423 c0-1.486,0.455-2.689,1.366-3.607c0.911-0.918,2.103-1.377,3.577-1.377c1.393,0,2.526,0.439,3.401,1.318 c0.879,0.879,1.319,2.037,1.319,3.475c0,1.478-0.456,2.669-1.366,3.574C13.885,35.786,12.716,36.236,11.282,36.236z M11.323,34.381 c0.762,0,1.375-0.26,1.839-0.78c0.464-0.52,0.696-1.244,0.696-2.171c0-0.966-0.226-1.718-0.676-2.256 c-0.451-0.538-1.053-0.806-1.805-0.806c-0.775,0-1.4,0.278-1.873,0.833c-0.473,0.551-0.71,1.281-0.71,2.19 c0,0.923,0.237,1.653,0.71,2.19C9.977,34.114,10.583,34.381,11.323,34.381z" />
        <path fill="#1565c0" d="M6.453,23h10.094C18.454,23,20,24.546,20,26.453v10.094C20,38.454,18.454,40,16.547,40H6.453 C4.546,40,3,38.454,3,36.547V26.453C3,24.546,4.546,23,6.453,23z" />
        <path fill="#fff" d="M11.453,36.518c-1.4,0-2.55-0.452-3.449-1.355c-0.899-0.903-1.348-2.082-1.348-3.537 c0-1.536,0.456-2.778,1.369-3.726c0.913-0.949,2.107-1.423,3.584-1.423c1.396,0,2.532,0.454,3.408,1.362 c0.881,0.908,1.321,2.105,1.321,3.591c0,1.527-0.456,2.758-1.369,3.692C14.061,36.053,12.889,36.518,11.453,36.518z M11.493,34.601 c0.763,0,1.378-0.269,1.843-0.806c0.465-0.538,0.698-1.285,0.698-2.243c0-0.998-0.226-1.775-0.677-2.331 c-0.452-0.556-1.055-0.833-1.809-0.833c-0.777,0-1.403,0.287-1.877,0.861c-0.474,0.569-0.711,1.323-0.711,2.263 c0,0.953,0.237,1.707,0.711,2.263C10.145,34.326,10.752,34.601,11.493,34.601z" />
      </svg>
    );
  }

  if (app === 'Edge') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path fill="#1e88e5" d="M40.69,35.42c-9.15,11.88-21.41,8.8-26.23,6.1 c-7.35-4.11-12.5-13.68-9.44-23.25c0.9-2.82,2.27-5.23,3.98-7.23c1.67,0.13,3.65,0.13,6-0.04c14-1,18,11,17,14 c-0.51,1.53-2.32,2.02-3.97,2.13c0.16-0.22,0.36-0.54,0.64-1.02c0.87-1.54,0.98-4.49-1.73-6.27c-2.61-1.7-5.43-0.65-6.88,1.28 c-1.45,1.92-0.88,4.81-0.37,6.09c2.2,5.52,6.26,6.95,9.02,7.78c2.76,0.83,6.86,0.71,9.05-0.19c2.18-0.91,2.8-1.43,3.22-0.97 C41.41,34.29,41.11,34.82,40.69,35.42z" />
        <path fill="#0d47a1" d="M40.732,35.42c-3.48,4.52-7.41,6.87-11.21,7.91 c-0.03,0.01-0.06,0.01-0.08,0.02c-2.2,0.42-3.95,0.08-5.85-0.29c-3.09-0.6-7.35-4.01-8.38-10.18c-0.88-5.31,1.63-9.81,5.59-12.54 c-0.26,0.24-0.49,0.5-0.7,0.78c-1.45,1.92-0.88,4.81-0.37,6.09c2.2,5.52,6.26,6.95,9.02,7.78c2.76,0.83,6.86,0.71,9.05-0.19 c2.18-0.91,2.8-1.43,3.22-0.97C41.452,34.29,41.152,34.82,40.732,35.42z" />
        <path fill="#00e5ff" d="M26.94,4.25c0.02,0.26,0.03,0.54,0.03,0.81c0,3.78-1.75,7.14-4.48,9.32 c-1.02-0.52-2.21-0.94-3.65-1.22c-4.07-0.78-10.63,1.1-13.3,5.77c-0.88,1.53-1.25,3.1-1.41,4.55c0.04-1.71,0.33-3.46,0.89-5.21 C8.31,8.01,17.86,3.05,26.94,4.25z" />
        <path fill="#00e676" d="M41.4,27.89c-2.76,2.78-6.27,2.86-8.67,2.73 c-2.41-0.12-3.59-0.82-4.69-1.5c-1.11-0.69-0.48-1.37-0.37-1.52c0.11-0.15,0.38-0.41,1-1.49c0.29-0.51,0.5-1.18,0.54-1.91 c4.62-3.43,7.96-8.49,9.16-14.34c2.92,2.95,4.3,6.21,4.79,7.61C44.04,19.99,44.71,24.56,41.4,27.89z" />
        <path fill="#1de9b6" d="M38.37,9.85v0.01c-1.2,5.85-4.54,10.91-9.16,14.34c0.03-0.42,0-0.87-0.1-1.32 c0-0.02-0.01-0.04-0.01-0.05c-0.25-1.47-0.99-3.33-2.22-4.77c-1.22-1.44-2.52-2.73-4.39-3.68c2.73-2.18,4.48-5.54,4.48-9.32 c0-0.27-0.01-0.55-0.03-0.81c0.4,0.05,0.79,0.11,1.19,0.19C32.74,5.33,36.04,7.49,38.37,9.85z" />
      </svg>
    );
  }

  if (app === 'Chrome') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 48 48"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path fill="#4caf50" d="M44,24c0,11.044-8.956,20-20,20c-11.044,0-20-8.956-20-20C4,12.956,12.956,4,24,4C35.044,4,44,12.956,44,24z" />
        <path fill="#ffc107" d="M24,4v20l8.66,5L24,44c11.044,0,20-8.956,20-20C44,12.956,35.044,4,24,4z" />
        <path fill="#f44336" d="M41.32,14H24l-8.66,5L6.68,14C10.146,8.021,16.6,4,24,4C31.4,4,37.854,8.021,41.32,14z" />
        <circle cx="24" cy="24" r="10" fill="#ffffff" />
        <circle cx="24" cy="24" r="7.5" fill="#2196f3" />
      </svg>
    );
  }

  if (app === 'Telegram') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="16"
        height="16"
        viewBox="0 0 24 24"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="12" fill="#039be5" />
        <path
          fill="#fff"
          d="m5.491 11.74 11.57-4.461c.537-.194 1.006.131.832.943l.001-.001-1.97 9.281c-.146.658-.537.818-1.084.508l-3-2.211-1.447 1.394c-.16.16-.295.295-.605.295l.213-3.053 5.56-5.023c.242-.213-.054-.333-.373-.121l-6.871 4.326-2.962-.924c-.643-.204-.657-.643.136-.953z"
        />
      </svg>
    );
  }

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="16"
      height="16"
      viewBox="0 0 48 48"
      style={{ flexShrink: 0 }}
      aria-hidden="true"
    >
      <path fill="#FFA000" d="M40,12H22l-4-4H8c-2.2,0-4,1.8-4,4v8h40v-4C44,13.8,42.2,12,40,12z" />
      <path fill="#FFCA28" d="M40,12H8c-2.2,0-4,1.8-4,4v20c0,2.2,1.8,4,4,4h32c2.2,0,4-1.8,4-4V16C44,13.8,42.2,12,40,12z" />
    </svg>
  );
}
