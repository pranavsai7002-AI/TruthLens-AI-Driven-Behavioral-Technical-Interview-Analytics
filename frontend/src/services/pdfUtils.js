import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';

export const downloadSessionPDF = (reportData = {}) => {
  const {
    sessionCode = 'N/A',
    candidateName = 'Unknown Candidate',
    interviewerName = 'Unknown Interviewer',
    duration = 0,
    aggregateStats = {},
    emotionHistory = [],
    technicalScore,
    communicationScore,
    finalFeedback = '',
    endTime = new Date().toISOString(),
  } = reportData;

  const {
    avgTruth = 0,
    avgConfidence = 0,
    avgStress = 0,
    dominantEmotion = 'neutral',
    consistencyScore = 0,
    totalFrames = 0,
    emotionCounts = {},
  } = aggregateStats;

  const doc = new jsPDF({ unit: 'mm', format: 'a4' });
  const W = doc.internal.pageSize.getWidth();

  const NEON = [56, 189, 248];
  const DARK = [15, 23, 42];
  const MID = [30, 41, 59];
  const LIGHT = [148, 163, 184];
  const WHITE = [255, 255, 255];
  const GREEN = [16, 185, 129];
  const RED = [239, 68, 68];

  doc.setFillColor(...DARK);
  doc.rect(0, 0, W, 45, 'F');
  doc.setFillColor(...NEON);
  doc.rect(0, 42, W, 3, 'F');

  doc.setTextColor(...WHITE);
  doc.setFontSize(26);
  doc.setFont('helvetica', 'bold');
  doc.text('TRUTHLENS', 14, 22);

  doc.setFontSize(9);
  doc.setFont('helvetica', 'normal');
  doc.setTextColor(...LIGHT);
  doc.text('BEHAVIORAL & TECHNICAL INTERVIEW REPORT  |  CNN-BiLSTM + SE ATTENTION', 14, 30);

  doc.setFillColor(...MID);
  doc.roundedRect(W - 60, 8, 50, 28, 3, 3, 'F');
  doc.setTextColor(...NEON);
  doc.setFontSize(8);
  doc.setFont('helvetica', 'bold');
  doc.text('SESSION CODE', W - 35, 16, { align: 'center' });
  doc.setFontSize(14);
  doc.text(sessionCode, W - 35, 28, { align: 'center' });

  let y = 55;
  doc.setFontSize(10);
  const metaLeft = [
    ['Candidate', candidateName],
    ['Interviewer', interviewerName],
    ['Date', new Date(endTime).toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })],
    ['Duration', `${Math.floor(duration / 60)}m ${duration % 60}s`],
    ['Frames Analyzed', String(totalFrames)],
  ];

  metaLeft.forEach(([label, val]) => {
    doc.setFont('helvetica', 'bold');
    doc.setTextColor(...LIGHT);
    doc.text(label + ':', 14, y);
    doc.setFont('helvetica', 'normal');
    doc.setTextColor(40, 50, 65);
    doc.text(String(val), 55, y);
    y += 7;
  });

  y += 4;
  doc.setFillColor(...DARK);
  doc.rect(0, y - 4, W, 58, 'F');

  const scores = [
    { label: 'STABILITY INDEX', value: avgTruth, color: GREEN },
    { label: 'CONFIDENCE LEVEL', value: avgConfidence, color: NEON },
    { label: 'STRESS INDICATOR', value: avgStress, color: RED },
    { label: 'CONSISTENCY', value: consistencyScore, color: NEON },
  ];

  const colW = (W - 28) / 4;
  scores.forEach(({ label, value, color }, i) => {
    const x = 14 + i * colW;
    const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);

    doc.setTextColor(...LIGHT);
    doc.setFontSize(7);
    doc.setFont('helvetica', 'bold');
    doc.text(label, x + colW / 2, y + 6, { align: 'center' });

    doc.setTextColor(...WHITE);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(20);
    doc.text(`${pct}%`, x + colW / 2, y + 20, { align: 'center' });

    doc.setFillColor(...MID);
    doc.roundedRect(x, y + 24, colW - 4, 5, 1, 1, 'F');
    doc.setFillColor(...color);
    const fillW = (colW - 4) * (pct / 100);
    if (fillW > 0) doc.roundedRect(x, y + 24, fillW, 5, 1, 1, 'F');
  });

  y += 40;
  doc.setFillColor(...MID);
  doc.roundedRect(14, y, 68, 10, 2, 2, 'F');
  doc.setTextColor(...NEON);
  doc.setFontSize(8);
  doc.setFont('helvetica', 'bold');
  doc.text('DOMINANT EXPRESSION:', 17, y + 6.5);
  doc.setTextColor(...WHITE);
  doc.text(String(dominantEmotion).toUpperCase(), 78, y + 6.5, { align: 'right' });

  y += 16;
  doc.setTextColor(30, 41, 59);
  doc.setFontSize(13);
  doc.setFont('helvetica', 'bold');
  doc.text('Executive Summary', 14, y);
  y += 4;

  const summaryBody = [
    ['Behavioral Stability Index', `${Math.round(avgTruth * 100)}%`, avgTruth >= 0.65 ? 'High Composure' : avgTruth >= 0.35 ? 'Moderate Composure' : 'Elevated Tension'],
    ['Expression Confidence', `${Math.round(avgConfidence * 100)}%`, avgConfidence >= 0.65 ? 'Confident Affect' : avgConfidence >= 0.4 ? 'Moderate Engagement' : 'Guarded / Low'],
    ['Stress Indicator', `${Math.round(avgStress * 100)}%`, avgStress <= 0.3 ? 'Composed' : avgStress <= 0.6 ? 'Some Tension' : 'High Tension'],
    ['Temporal Consistency', `${Math.round(consistencyScore * 100)}%`, consistencyScore >= 0.65 ? 'Consistent' : 'Variable'],
    ['Dominant Expression', String(dominantEmotion).toUpperCase(), '—'],
  ];
  if (technicalScore !== undefined && technicalScore !== null) {
    summaryBody.push(['Technical Score', `${Math.round(technicalScore)} / 100`, 'Interviewer Rating']);
  }
  if (communicationScore !== undefined && communicationScore !== null) {
    summaryBody.push(['Communication Score', `${Math.round(communicationScore)} / 100`, 'Interviewer Rating']);
  }

  autoTable(doc, {
    startY: y,
    head: [['Metric', 'Score', 'Advisory Interpretation']],
    body: summaryBody,
    theme: 'grid',
    headStyles: { fillColor: NEON, textColor: WHITE, fontStyle: 'bold', fontSize: 9 },
    bodyStyles: { fontSize: 9, textColor: [40, 50, 65] },
    alternateRowStyles: { fillColor: [245, 248, 252] },
  });

  let nextY = (doc.lastAutoTable?.finalY ?? 160) + 10;

  if (finalFeedback) {
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.setTextColor(30, 41, 59);
    doc.text('Interviewer Notes', 14, nextY);
    nextY += 5;
    doc.setFontSize(9);
    doc.setFont('helvetica', 'normal');
    const lines = doc.splitTextToSize(finalFeedback, W - 28);
    doc.text(lines, 14, nextY);
    nextY += lines.length * 5 + 6;
  }

  if (Object.keys(emotionCounts).length > 0) {
    doc.setFontSize(13);
    doc.setFont('helvetica', 'bold');
    doc.setTextColor(30, 41, 59);
    doc.text('Expression Distribution', 14, nextY);
    nextY += 4;

    const emotionRows = Object.entries(emotionCounts)
      .sort(([, a], [, b]) => b - a)
      .map(([emotion, count]) => [
        emotion.charAt(0).toUpperCase() + emotion.slice(1),
        String(count),
        `${totalFrames > 0 ? Math.round((count / totalFrames) * 100) : 0}%`,
      ]);

    autoTable(doc, {
      startY: nextY,
      head: [['Emotion Class', 'Frame Count', 'Percentage']],
      body: emotionRows,
      theme: 'striped',
      headStyles: { fillColor: MID, textColor: WHITE, fontStyle: 'bold', fontSize: 9 },
      bodyStyles: { fontSize: 9, textColor: [40, 50, 65] },
    });

    nextY = (doc.lastAutoTable?.finalY ?? nextY + 40) + 10;
  }

  if (emotionHistory.length > 0) {
    if (nextY > 225) {
      doc.addPage();
      nextY = 20;
    }
    doc.setFontSize(13);
    doc.setFont('helvetica', 'bold');
    doc.setTextColor(30, 41, 59);
    doc.text(`Behavioral Timeline (${emotionHistory.length} intervals)`, 14, nextY);
    nextY += 4;

    const timelineRows = emotionHistory.slice(-60).map((entry) => [
      entry.label || '',
      (entry.emotion || '').toUpperCase(),
      `${entry.truth ?? 0}%`,
      `${entry.confidence ?? 0}%`,
      `${entry.stress ?? 0}%`,
    ]);

    autoTable(doc, {
      startY: nextY,
      head: [['Time', 'Expression', 'Stability', 'Confidence', 'Stress']],
      body: timelineRows,
      theme: 'grid',
      headStyles: { fillColor: NEON, textColor: WHITE, fontStyle: 'bold', fontSize: 8 },
      bodyStyles: { fontSize: 8, textColor: [40, 50, 65] },
      alternateRowStyles: { fillColor: [245, 248, 252] },
    });
    nextY = (doc.lastAutoTable?.finalY ?? nextY + 40) + 8;
  }

  // Ethical Notice
  if (nextY > 255) {
    doc.addPage();
    nextY = 20;
  }
  doc.setFontSize(8);
  doc.setTextColor(100, 116, 139);
  const disclaimer = doc.splitTextToSize(
    'Disclaimer: Emotion outputs represent estimated facial-expression classifications from the CNN-BiLSTM + SE Attention model, not proof of honesty, deception, or psychological state.',
    W - 28
  );
  doc.text(disclaimer, 14, nextY);

  const pageCount = doc.internal.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFillColor(...DARK);
    doc.rect(0, 285, W, 12, 'F');
    doc.setFontSize(7);
    doc.setTextColor(...LIGHT);
    doc.text(
      `Page ${i} of ${pageCount}  |  TruthLens AI Analytics  |  ${new Date().toLocaleString()}`,
      W / 2,
      292,
      { align: 'center' }
    );
  }

  doc.save(`TruthLens_Report_${sessionCode}_${new Date().toISOString().slice(0, 10)}.pdf`);
};
