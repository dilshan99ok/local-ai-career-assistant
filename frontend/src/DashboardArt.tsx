const paths = {
  "AI settings": "M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  Upload: 'M12 16V3M6 9l6-6 6 6M4 14v6h16v-6',
  Back: 'M20 12H4m7-7-7 7 7 7',
  Pin: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 0 1 16 0 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  Edit: 'M15 5l4 4M4 20l5-1L21 7l-4-4L5 15z',
  External: 'M14 3h7v7M21 3 11 13M10 5H4v15h15v-6',
  Mail: 'M2 5h20v14H2z M2 6l10 7L22 6',
  Phone: 'M5 3h4l2 5-3 2q2 4 6 6l2-3 5 2v4q-1 4-9-1T3 6z',
  Contact: 'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21a8 7 0 0 1 16 0',
  Document: 'M5 3h10l4 4v14H5z M9 12h6 M9 16h5',
  Overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  Jobs: 'M3 7h18v13H3z M8 7V4h8v3 M3 11q9 5 18 0 M12 12v3',
  Applications: 'M8 5H4v16h16V5h-4 M8 3h8v5H8z M8 14l3 3 5-6',
  'CV Library': 'M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6 M9 16h5',
  Interview: 'M3 4h18v13H10l-5 4v-4H3z M8 9h8 M8 12h4',
  Due: 'M5 16l1-3V9a6 6 0 0 1 12 0v4l1 3 1 1H4z M10 20q2 2 4 0',
  Plus: 'M12 5v14M5 12h14',
  Check: 'M4 12l5 5L20 6',
  Person: 'M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M3 21a8 8 0 0 1 13-6 M19 14v7 M15.5 17.5h7',
  Folder: 'M2 6V4h8l3 3h9v13H2z M2 10h20',
  Chart: 'M4 4v16h17 M9 15v-4 M14 15V5 M19 15V8',
  Clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2',
};
export function Icon({ name }: { name: string }) {
  return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name as keyof typeof paths]} /></svg>;
}

export function FlightMark() {
  return <svg aria-hidden="true" width="29" height="29" viewBox="0 0 32 32">
    <path fill="#fff" d="M2 13 30 3 19 29l-5-11z"/>
    <path fill="#a4eeed" d="m14 18-4 8 1-10L30 3z"/>
  </svg>;
}

export function CompanyMark({ company }: { company: string }) {
  const words = company?.trim().split(/\s+/) || [];
  const initials = words.slice(0,2).map(word => word[0]).join('').toUpperCase();
  return <span className="company-mark" aria-hidden="true" data-tone={(initials.charCodeAt(0) || 0) % 5}>{initials || <Icon name="Jobs"/>}</span>;
}
