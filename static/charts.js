/**
 * EMR 时间戳异常检测 - 图表可视化模块
 * 使用 Chart.js 实现各类数据可视化
 */

(function() {
    'use strict';

    // 存储已创建的 Chart 实例，避免重复创建
    const chartInstances = {};

    // ============== 工具函数 ==============

    /**
     * 销毁已存在的 Chart 实例
     * @param {string} chartId - 图表 ID
     */
    function destroyChart(chartId) {
        if (chartInstances[chartId]) {
            chartInstances[chartId].destroy();
            delete chartInstances[chartId];
        }
    }

    /**
     * 获取颜色方案
     * @param {string} type - 颜色类型: 'high' | 'suspect' | 'normal' | 'gradient'
     * @returns {string|string[]} 颜色值
     */
    function getChartColors(type) {
        const colors = {
            high: 'rgba(239, 68, 68, 0.8)',      // 红色
            highBorder: 'rgba(239, 68, 68, 1)',
            suspect: 'rgba(251, 191, 36, 0.8)',   // 黄色
            suspectBorder: 'rgba(251, 191, 36, 1)',
            normal: 'rgba(34, 197, 94, 0.8)',     // 绿色
            normalBorder: 'rgba(34, 197, 94, 1)',
            primary: 'rgba(59, 130, 246, 0.8)',   // 蓝色
            primaryBorder: 'rgba(59, 130, 246, 1)',
            text: '#64748b',
            grid: 'rgba(148, 163, 184, 0.2)'
        };
        return colors[type] || colors.primary;
    }

    // ============== 时间间隔分布图 ==============

    /**
     * 绘制时间间隔分布图
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Array} reports - 分析报告数组
     */
    function renderIntervalDistributionChart(canvas, reports) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        // 提取所有间隔分数
        const intervalScores = reports
            .map(r => r.interval_score?.score)
            .filter(s => s !== undefined && s !== null);

        if (intervalScores.length === 0) {
            console.warn('无可用的间隔分数数据');
            return null;
        }

        // 计算分布区间 (0-0.2, 0.2-0.4, 0.4-0.6, 0.6-0.8, 0.8-1.0)
        const buckets = [0, 0, 0, 0, 0];
        intervalScores.forEach(score => {
            if (score < 0.2) buckets[0]++;
            else if (score < 0.4) buckets[1]++;
            else if (score < 0.6) buckets[2]++;
            else if (score < 0.8) buckets[3]++;
            else buckets[4]++;
        });

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        chartInstances[canvasId] = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['0-0.2', '0.2-0.4', '0.4-0.6', '0.6-0.8', '0.8-1.0'],
                datasets: [{
                    label: '病历数量',
                    data: buckets,
                    backgroundColor: [
                        'rgba(34, 197, 94, 0.7)',
                        'rgba(34, 197, 94, 0.7)',
                        'rgba(251, 191, 36, 0.7)',
                        'rgba(251, 191, 36, 0.7)',
                        'rgba(239, 68, 68, 0.7)'
                    ],
                    borderColor: [
                        'rgba(34, 197, 94, 1)',
                        'rgba(34, 197, 94, 1)',
                        'rgba(251, 191, 36, 1)',
                        'rgba(251, 191, 36, 1)',
                        'rgba(239, 68, 68, 1)'
                    ],
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    title: {
                        display: true,
                        text: '时间间隔异常分数分布',
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const total = intervalScores.length;
                                const percent = ((context.raw / total) * 100).toFixed(1);
                                return `${context.raw} 份病历 (${percent}%)`;
                            }
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            stepSize: 1,
                            color: getChartColors('text')
                        },
                        title: {
                            display: true,
                            text: '病历数量',
                            color: getChartColors('text')
                        },
                        grid: { color: getChartColors('grid') }
                    },
                    x: {
                        ticks: { color: getChartColors('text') },
                        title: {
                            display: true,
                            text: '异常分数区间',
                            color: getChartColors('text')
                        },
                        grid: { display: false }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 书写时长对比图 ==============

    /**
     * 绘制书写时长对比图
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Array} reports - 分析报告数组
     * @param {Object} baseline - 基线数据 { avgDuration, avgChars }
     */
    function renderDurationComparisonChart(canvas, reports, baseline = null) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        // 提取时长分数
        const durationData = reports
            .filter(r => r.duration_score?.score !== undefined)
            .map(r => ({
                recordId: r.record_id || 'N/A',
                score: r.duration_score.score,
                details: r.duration_score.details || {}
            }));

        if (durationData.length === 0) {
            console.warn('无可用的时长数据');
            return null;
        }

        // 取前15条进行展示
        const displayData = durationData.slice(0, 15);
        const labels = displayData.map(d => d.recordId);
        const scores = displayData.map(d => d.score);

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        // 计算平均分作为基线
        const avgScore = scores.reduce((a, b) => a + b, 0) / scores.length;

        // 颜色：高于基线红色，低于基线绿色
        const backgroundColors = scores.map(s =>
            s > 0.6 ? 'rgba(239, 68, 68, 0.7)' :
            s > 0.3 ? 'rgba(251, 191, 36, 0.7)' :
            'rgba(34, 197, 94, 0.7)'
        );
        const borderColors = scores.map(s =>
            s > 0.6 ? 'rgba(239, 68, 68, 1)' :
            s > 0.3 ? 'rgba(251, 191, 36, 1)' :
            'rgba(34, 197, 94, 1)'
        );

        chartInstances[canvasId] = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: '时长异常分数',
                        data: scores,
                        backgroundColor: backgroundColors,
                        borderColor: borderColors,
                        borderWidth: 1
                    },
                    {
                        label: '平均基线',
                        data: Array(labels.length).fill(avgScore),
                        type: 'line',
                        borderColor: 'rgba(59, 130, 246, 1)',
                        borderWidth: 2,
                        borderDash: [5, 5],
                        fill: false,
                        pointRadius: 0,
                        tension: 0
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { color: getChartColors('text') }
                    },
                    title: {
                        display: true,
                        text: '书写时长异常分数对比（横向）',
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            afterLabel: function(context) {
                                const data = displayData[context.dataIndex];
                                if (data.details) {
                                    const duration = data.details.total_duration_minutes;
                                    const chars = data.details.char_count;
                                    if (duration || chars) {
                                        return `时长: ${duration || '?'}分钟 | 字数: ${chars || '?'}`;
                                    }
                                }
                                return '';
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        max: 1,
                        ticks: { color: getChartColors('text') },
                        title: {
                            display: true,
                            text: '异常分数',
                            color: getChartColors('text')
                        },
                        grid: { color: getChartColors('grid') }
                    },
                    y: {
                        ticks: { color: getChartColors('text') },
                        grid: { display: false }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 异常分数热力图 ==============

    /**
     * 绘制异常分数热力图
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Array} reports - 分析报告数组
     */
    function renderAnomalyHeatmap(canvas, reports) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        // 筛选有分数的病历
        const validReports = reports.filter(r =>
            r.interval_score?.score !== undefined ||
            r.duration_score?.score !== undefined ||
            r.sequence_score?.score !== undefined ||
            r.distribution_score?.score !== undefined
        );

        if (validReports.length === 0) {
            console.warn('无可用的异常分数数据');
            return null;
        }

        // 取前20条病历
        const displayReports = validReports.slice(0, 20);
        const labels = displayReports.map(r => r.record_id || 'N/A');

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        // 由于 Chart.js 没有原生热力图，我们用带颜色的条形图模拟
        chartInstances[canvasId] = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: '间隔分数',
                        data: displayReports.map(r => r.interval_score?.score ?? null),
                        backgroundColor: displayReports.map(r =>
                            r.interval_score?.score >= 0.7 ? 'rgba(239, 68, 68, 0.8)' :
                            r.interval_score?.score >= 0.4 ? 'rgba(251, 191, 36, 0.8)' :
                            'rgba(34, 197, 94, 0.8)'
                        ),
                        borderWidth: 0
                    },
                    {
                        label: '时长分数',
                        data: displayReports.map(r => r.duration_score?.score ?? null),
                        backgroundColor: displayReports.map(r =>
                            r.duration_score?.score >= 0.7 ? 'rgba(239, 68, 68, 0.8)' :
                            r.duration_score?.score >= 0.4 ? 'rgba(251, 191, 36, 0.8)' :
                            'rgba(34, 197, 94, 0.8)'
                        ),
                        borderWidth: 0
                    },
                    {
                        label: '序列分数',
                        data: displayReports.map(r => r.sequence_score?.score ?? null),
                        backgroundColor: displayReports.map(r =>
                            r.sequence_score?.score >= 0.7 ? 'rgba(239, 68, 68, 0.8)' :
                            r.sequence_score?.score >= 0.4 ? 'rgba(251, 191, 36, 0.8)' :
                            'rgba(34, 197, 94, 0.8)'
                        ),
                        borderWidth: 0
                    },
                    {
                        label: '分布分数',
                        data: displayReports.map(r => r.distribution_score?.score ?? null),
                        backgroundColor: displayReports.map(r =>
                            r.distribution_score?.score >= 0.7 ? 'rgba(239, 68, 68, 0.8)' :
                            r.distribution_score?.score >= 0.4 ? 'rgba(251, 191, 36, 0.8)' :
                            'rgba(34, 197, 94, 0.8)'
                        ),
                        borderWidth: 0
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { color: getChartColors('text') }
                    },
                    title: {
                        display: true,
                        text: '各维度异常分数热力图（颜色表示异常程度）',
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const score = context.raw;
                                if (score === null) return `${context.dataset.label}: 无数据`;
                                const level = score >= 0.7 ? '高危' : score >= 0.4 ? '警告' : '正常';
                                return `${context.dataset.label}: ${score.toFixed(2)} (${level})`;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        stacked: false,
                        ticks: { color: getChartColors('text'), maxRotation: 45 },
                        grid: { display: false }
                    },
                    y: {
                        beginAtZero: true,
                        max: 1,
                        ticks: { color: getChartColors('text') },
                        title: {
                            display: true,
                            text: '异常分数',
                            color: getChartColors('text')
                        },
                        grid: { color: getChartColors('grid') }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 综合异常分数分布图 ==============

    /**
     * 绘制综合异常分数分布图
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Array} reports - 分析报告数组
     */
    function renderOverallScoreDistribution(canvas, reports) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        const overallScores = reports
            .map(r => r.overall_score)
            .filter(s => s !== undefined && s !== null);

        if (overallScores.length === 0) {
            console.warn('无可用的综合分数数据');
            return null;
        }

        // 计算分布区间
        const buckets = [0, 0, 0, 0, 0];
        overallScores.forEach(score => {
            if (score < 0.2) buckets[0]++;
            else if (score < 0.4) buckets[1]++;
            else if (score < 0.6) buckets[2]++;
            else if (score < 0.8) buckets[3]++;
            else buckets[4]++;
        });

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        chartInstances[canvasId] = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['正常 (0-0.2)', '低风险 (0.2-0.4)', '中风险 (0.4-0.6)', '高风险 (0.6-0.8)', '极高风险 (0.8-1.0)'],
                datasets: [{
                    data: buckets,
                    backgroundColor: [
                        'rgba(34, 197, 94, 0.8)',
                        'rgba(132, 204, 22, 0.8)',
                        'rgba(251, 191, 36, 0.8)',
                        'rgba(249, 115, 22, 0.8)',
                        'rgba(239, 68, 68, 0.8)'
                    ],
                    borderColor: [
                        'rgba(34, 197, 94, 1)',
                        'rgba(132, 204, 22, 1)',
                        'rgba(251, 191, 36, 1)',
                        'rgba(249, 115, 22, 1)',
                        'rgba(239, 68, 68, 1)'
                    ],
                    borderWidth: 2
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                        labels: { color: getChartColors('text'), padding: 12 }
                    },
                    title: {
                        display: true,
                        text: '综合异常分数分布',
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const total = overallScores.length;
                                const percent = ((context.raw / total) * 100).toFixed(1);
                                return `${context.label}: ${context.raw} 份 (${percent}%)`;
                            }
                        }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 单份病历时间轴可视化 ==============

    /**
     * 绘制单份病历的异常时间轴
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Object} report - 单份病历报告
     * @param {Array} rawData - 原始时间戳数据（如果有）
     */
    function renderAnomalyTimeline(canvas, report, rawData = null) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        if (!report) {
            console.warn('无可用报告数据');
            return null;
        }

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        // 构建时间轴数据
        const factors = report.primary_factors || [];
        const dimensionScores = [
            { name: '间隔', score: report.interval_score?.score || 0, weight: report.interval_score?.weight || 0.3 },
            { name: '时长', score: report.duration_score?.score || 0, weight: report.duration_score?.weight || 0.3 },
            { name: '序列', score: report.sequence_score?.score || 0, weight: report.sequence_score?.weight || 0.2 },
            { name: '分布', score: report.distribution_score?.score || 0, weight: report.distribution_score?.weight || 0.2 }
        ];

        // 找出最高分的维度
        const maxScoreDim = dimensionScores.reduce((max, dim) =>
            dim.score > max.score ? dim : max, dimensionScores[0]);

        // 创建时间轴标签和数据
        const labels = ['间隔异常', '时长异常', '序列异常', '分布异常', '综合评分'];
        const scores = [
            report.interval_score?.score || 0,
            report.duration_score?.score || 0,
            report.sequence_score?.score || 0,
            report.distribution_score?.score || 0,
            report.overall_score || 0
        ];

        // 颜色：每个维度根据分数着色
        const backgroundColors = scores.map(s =>
            s >= 0.7 ? 'rgba(239, 68, 68, 0.8)' :
            s >= 0.4 ? 'rgba(251, 191, 36, 0.8)' :
            'rgba(34, 197, 94, 0.8)'
        );

        chartInstances[canvasId] = new Chart(ctx, {
            type: 'radar',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: '异常分数',
                        data: scores,
                        backgroundColor: 'rgba(59, 130, 246, 0.3)',
                        borderColor: 'rgba(59, 130, 246, 1)',
                        borderWidth: 2,
                        pointBackgroundColor: backgroundColors,
                        pointBorderColor: backgroundColors.map(c => c.replace('0.8', '1')),
                        pointRadius: 6,
                        pointHoverRadius: 8
                    },
                    {
                        label: '警戒线 (0.4)',
                        data: [0.4, 0.4, 0.4, 0.4, 0.4],
                        backgroundColor: 'transparent',
                        borderColor: 'rgba(251, 191, 36, 0.5)',
                        borderWidth: 1,
                        borderDash: [5, 5],
                        pointRadius: 0
                    },
                    {
                        label: '危险线 (0.7)',
                        data: [0.7, 0.7, 0.7, 0.7, 0.7],
                        backgroundColor: 'transparent',
                        borderColor: 'rgba(239, 68, 68, 0.5)',
                        borderWidth: 1,
                        borderDash: [5, 5],
                        pointRadius: 0
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { color: getChartColors('text'), boxWidth: 12, padding: 8 }
                    },
                    title: {
                        display: true,
                        text: `病历 ${report.record_id || 'N/A'} 异常维度分析`,
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                if (context.datasetIndex === 0) {
                                    const level = context.raw >= 0.7 ? '高危' :
                                                 context.raw >= 0.4 ? '警告' : '正常';
                                    return `${context.label}: ${context.raw.toFixed(2)} (${level})`;
                                }
                                return '';
                            }
                        }
                    }
                },
                scales: {
                    r: {
                        beginAtZero: true,
                        max: 1,
                        ticks: {
                            stepSize: 0.2,
                            color: getChartColors('text'),
                            backdropColor: 'transparent'
                        },
                        pointLabels: {
                            color: getChartColors('text'),
                            font: { size: 11 }
                        },
                        grid: { color: getChartColors('grid') },
                        angleLines: { color: getChartColors('grid') }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 编辑时间线散点图 ==============

    /**
     * 绘制编辑操作时间线散点图
     * @param {HTMLCanvasElement|string} canvas - Canvas 元素或 ID
     * @param {Object} report - 单份病历报告
     * @param {Array} operations - 操作记录数组 [{time, char_count, is_anomaly}]
     */
    function renderEditTimeline(canvas, report, operations = []) {
        const canvasId = typeof canvas === 'string' ? canvas : canvas.id;
        destroyChart(canvasId);

        // 如果没有操作数据，从 report details 构建模拟数据
        if (operations.length === 0 && report.interval_score?.details) {
            const details = report.interval_score.details;
            if (details.intervals) {
                // 从间隔数据构建操作序列
                let baseTime = new Date('2024-01-15T10:00:00');
                operations = details.intervals.map((interval, i) => ({
                    time: new Date(baseTime.getTime() + i * interval * 1000),
                    interval: interval,
                    is_anomaly: interval < 30  // 小于30秒视为异常
                }));
            }
        }

        if (operations.length === 0) {
            // 无数据时不创建图表
            return null;
        }

        const ctx = typeof canvas === 'string'
            ? document.getElementById(canvasId).getContext('2d')
            : canvas.getContext('2d');

        // 转换为相对时间（分钟）
        const firstTime = operations[0].time;
        const relativeTimes = operations.map(op =>
            (op.time - firstTime) / 60000  // 转换为分钟
        );

        chartInstances[canvasId] = new Chart(ctx, {
            type: 'scatter',
            data: {
                datasets: [
                    {
                        label: '正常操作',
                        data: operations
                            .filter(op => !op.is_anomaly)
                            .map((op, i) => ({
                                x: (op.time - firstTime) / 60000,
                                y: i + 1
                            })),
                        backgroundColor: 'rgba(34, 197, 94, 0.7)',
                        pointRadius: 6,
                        pointStyle: 'circle'
                    },
                    {
                        label: '可疑操作 (<30秒)',
                        data: operations
                            .filter(op => op.is_anomaly)
                            .map((op, i) => ({
                                x: (op.time - firstTime) / 60000,
                                y: operations.findIndex((o, j) => j <= i && o.is_anomaly) + 1
                            })),
                        backgroundColor: 'rgba(239, 68, 68, 0.8)',
                        pointRadius: 8,
                        pointStyle: 'triangle'
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { color: getChartColors('text') }
                    },
                    title: {
                        display: true,
                        text: '编辑操作时间线（X轴：相对时间分钟，Y轴：操作序号）',
                        font: { size: 14, weight: 'bold' }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const op = operations[context.dataIndex];
                                if (!op) return '';
                                const relTime = ((op.time - firstTime) / 60000).toFixed(1);
                                return `操作 #${context.dataIndex + 1} | ${relTime}分钟 | 间隔:${op.interval}秒`;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        title: {
                            display: true,
                            text: '相对时间（分钟）',
                            color: getChartColors('text')
                        },
                        grid: { color: getChartColors('grid') },
                        ticks: { color: getChartColors('text') }
                    },
                    y: {
                        title: {
                            display: true,
                            text: '操作序号',
                            color: getChartColors('text')
                        },
                        grid: { color: getChartColors('grid') },
                        ticks: { color: getChartColors('text') }
                    }
                }
            }
        });

        return chartInstances[canvasId];
    }

    // ============== 批量创建结果页图表 ==============

    /**
     * 在结果页面批量创建所有图表
     * @param {Array} reports - 分析报告数组
     */
    function renderResultCharts(reports) {
        // 1. 综合分数分布（饼图）
        const overallCanvas = document.getElementById('overallScoreChart');
        if (overallCanvas) {
            renderOverallScoreDistribution(overallCanvas, reports);
        }

        // 2. 时间间隔分布
        const intervalCanvas = document.getElementById('intervalDistChart');
        if (intervalCanvas) {
            renderIntervalDistributionChart(intervalCanvas, reports);
        }

        // 3. 时长对比
        const durationCanvas = document.getElementById('durationChart');
        if (durationCanvas) {
            renderDurationComparisonChart(durationCanvas, reports);
        }

        // 4. 热力图
        const heatmapCanvas = document.getElementById('heatmapChart');
        if (heatmapCanvas) {
            renderAnomalyHeatmap(heatmapCanvas, reports);
        }
    }

    // ============== 批量销毁所有图表 ==============

    /**
     * 销毁所有已创建的图表实例
     */
    function destroyAllCharts() {
        Object.keys(chartInstances).forEach(key => {
            if (chartInstances[key]) {
                chartInstances[key].destroy();
                delete chartInstances[key];
            }
        });
    }

    // ============== 导出公共 API ==============

    window.EMRCharts = {
        // 单一图表
        renderIntervalDistributionChart,
        renderDurationComparisonChart,
        renderAnomalyHeatmap,
        renderOverallScoreDistribution,
        renderAnomalyTimeline,
        renderEditTimeline,

        // 批量图表
        renderResultCharts,

        // 工具
        destroyChart,
        destroyAllCharts,

        // 颜色
        getChartColors
    };

})();
