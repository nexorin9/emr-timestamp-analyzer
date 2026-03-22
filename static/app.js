/**
 * EMR 时间戳异常检测 - 前端核心逻辑
 * 包含文件上传、分析、交互等功能
 */

(function() {
    'use strict';

    // ============== 共享工具函数 ==============

    /**
     * 显示 Toast 提示
     * @param {string} message - 提示消息
     * @param {string} type - 类型: 'success' | 'error'
     */
    function showToast(message, type = 'success') {
        const toast = document.getElementById('toast');
        if (!toast) return;
        toast.textContent = message;
        toast.className = 'toast ' + type + ' show';
        setTimeout(() => {
            toast.classList.remove('show');
        }, 3000);
    }

    /**
     * 下载文件
     * @param {string} content - 文件内容
     * @param {string} filename - 文件名
     * @param {string} mimeType - MIME 类型
     */
    function downloadFile(content, filename, mimeType) {
        const blob = new Blob(['\ufeff' + content], { type: mimeType });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
    }

    /**
     * 获取异常等级标签
     * @param {string} level - 等级: 'high' | 'suspect' | 'normal'
     * @returns {string} 中文标签
     */
    function getLevelLabel(level) {
        const labels = { high: '高度疑似', suspect: '疑似', normal: '正常' };
        return labels[level] || level;
    }

    /**
     * 根据分数获取 CSS 类名
     * @param {number} score - 分数 (0-1)
     * @returns {string} 类名: 'low' | 'medium' | 'high'
     */
    function getScoreClass(score) {
        if (score >= 0.7) return 'high';
        if (score >= 0.4) return 'medium';
        return 'low';
    }

    // ============== 文件上传模块 ==============

    let selectedFile = null;

    /**
     * 初始化文件上传功能
     */
    function initFileUpload() {
        const uploadArea = document.getElementById('uploadArea');
        const fileInput = document.getElementById('fileInput');
        const fileNameDisplay = document.getElementById('fileName');
        const analyzeBtn = document.getElementById('analyzeBtn');

        if (!uploadArea || !fileInput) return;

        // 点击上传区域触发文件选择
        uploadArea.addEventListener('click', () => fileInput.click());

        // 拖拽悬停效果
        uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadArea.classList.add('dragover');
        });

        uploadArea.addEventListener('dragleave', () => {
            uploadArea.classList.remove('dragover');
        });

        // 拖拽放下处理
        uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadArea.classList.remove('dragover');
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                handleFile(files[0], fileNameDisplay, analyzeBtn);
            }
        });

        // 文件 input change 处理
        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFile(e.target.files[0], fileNameDisplay, analyzeBtn);
            }
        });
    }

    /**
     * 处理选中的文件
     * @param {File} file - 文件对象
     * @param {HTMLElement} fileNameDisplay - 文件名显示元素
     * @param {HTMLElement} analyzeBtn - 分析按钮
     */
    function handleFile(file, fileNameDisplay, analyzeBtn) {
        const validTypes = ['.csv', '.xlsx', '.xls', '.json', '.jsonl'];
        const ext = '.' + file.name.split('.').pop().toLowerCase();

        if (!validTypes.includes(ext)) {
            showToast('不支持的文件类型', 'error');
            return;
        }

        selectedFile = file;
        if (fileNameDisplay) {
            fileNameDisplay.textContent = '已选择: ' + file.name;
        }
        if (analyzeBtn) {
            analyzeBtn.disabled = false;
        }
    }

    /**
     * 获取当前选中的文件
     * @returns {File|null}
     */
    function getSelectedFile() {
        return selectedFile;
    }

    // ============== 权重滑块模块 ==============

    /**
     * 初始化权重滑块
     */
    function initWeightSliders() {
        const weightSliders = ['intervalWeight', 'durationWeight', 'sequenceWeight', 'distributionWeight'];

        weightSliders.forEach(id => {
            const slider = document.getElementById(id);
            const valueDisplay = document.getElementById(id + 'Value');

            if (!slider || !valueDisplay) return;

            slider.addEventListener('input', () => {
                valueDisplay.textContent = slider.value;
            });
        });
    }

    /**
     * 获取当前权重配置
     * @returns {Object} 权重对象
     */
    function getWeightsConfig() {
        return {
            interval: parseFloat(document.getElementById('intervalWeight')?.value || '0.3'),
            duration: parseFloat(document.getElementById('durationWeight')?.value || '0.3'),
            sequence: parseFloat(document.getElementById('sequenceWeight')?.value || '0.2'),
            distribution: parseFloat(document.getElementById('distributionWeight')?.value || '0.2')
        };
    }

    // ============== 分析进度模块 ==============

    let progressInterval = null;

    /**
     * 重置进度显示
     */
    function resetProgress() {
        const analyzeBtn = document.getElementById('analyzeBtn');
        const progressContainer = document.getElementById('progressContainer');
        const progressBar = document.getElementById('progressBar');

        if (analyzeBtn) analyzeBtn.disabled = false;
        if (progressContainer) progressContainer.classList.remove('active');
        if (progressBar) progressBar.style.width = '0%';

        if (progressInterval) {
            clearInterval(progressInterval);
            progressInterval = null;
        }
    }

    /**
     * 显示进度
     * @param {number} percent - 进度百分比
     * @param {string} text - 进度文本
     */
    function updateProgress(percent, text) {
        const progressBar = document.getElementById('progressBar');
        const progressText = document.getElementById('progressText');

        if (progressBar) progressBar.style.width = percent + '%';
        if (progressText) progressText.textContent = text;
    }

    /**
     * 激活进度显示
     */
    function activateProgress() {
        const progressContainer = document.getElementById('progressContainer');
        const analyzeBtn = document.getElementById('analyzeBtn');

        if (analyzeBtn) analyzeBtn.disabled = true;
        if (progressContainer) progressContainer.classList.add('active');

        // 模拟进度动画
        let fakeProgress = 0;
        progressInterval = setInterval(() => {
            fakeProgress += Math.random() * 5;
            if (fakeProgress > 90) fakeProgress = 90;
            updateProgress(fakeProgress, '正在分析...');
        }, 500);
    }

    // ============== 分析请求模块 ==============

    /**
     * 执行分析
     * @param {File} file - 要分析的文件
     * @param {Object} options - 可选参数
     * @returns {Promise<Object>} 分析结果
     */
    async function performAnalysis(file, options = {}) {
        const analyzeBtn = document.getElementById('analyzeBtn');
        if (analyzeBtn) analyzeBtn.disabled = true;
        activateProgress();

        const formData = new FormData();
        formData.append('file', file);

        // 添加可选参数
        const timestampCol = document.getElementById('timestampColumn')?.value;
        const recordIdCol = document.getElementById('recordIdColumn')?.value;
        if (timestampCol) formData.append('timestamp_column', timestampCol);
        if (recordIdCol) formData.append('record_id_column', recordIdCol);

        // 添加权重
        const weights = getWeightsConfig();
        formData.append('weights_interval', weights.interval.toString());
        formData.append('weights_duration', weights.duration.toString());
        formData.append('weights_sequence', weights.sequence.toString());
        formData.append('weights_distribution', weights.distribution.toString());

        try {
            updateProgress(30, '正在上传和解析文件...');

            const response = await fetch('/analyze', {
                method: 'POST',
                body: formData
            });

            updateProgress(80, '正在生成报告...');

            const result = await response.json();

            if (result.success) {
                updateProgress(100, '分析完成！');
                // 将结果存储到 sessionStorage 并跳转到结果页
                sessionStorage.setItem('analysisResult', JSON.stringify(result.data));
                setTimeout(() => {
                    window.location.href = 'result.html';
                }, 500);
                return result.data;
            } else {
                showToast('分析失败: ' + result.error, 'error');
                resetProgress();
                throw new Error(result.error);
            }
        } catch (error) {
            showToast('网络错误: ' + error.message, 'error');
            resetProgress();
            throw error;
        }
    }

    /**
     * 初始化分析按钮
     */
    function initAnalyzeButton() {
        const analyzeBtn = document.getElementById('analyzeBtn');
        if (!analyzeBtn) return;

        analyzeBtn.addEventListener('click', async () => {
            const file = getSelectedFile();
            if (!file) return;
            await performAnalysis(file);
        });
    }

    // ============== 导出功能模块 ==============

    /**
     * 导出结果为 JSON
     * @param {Object} data - 要导出的数据
     * @param {string} filename - 文件名
     */
    function exportAsJSON(data, filename = 'analysis_result.json') {
        const json = JSON.stringify(data, null, 2);
        downloadFile(json, filename, 'application/json');
        showToast('JSON 导出成功', 'success');
    }

    /**
     * 导出结果为 CSV
     * @param {Array} reports - 报告数组
     * @param {string} filename - 文件名
     */
    function exportAsCSV(reports, filename = 'analysis_result.csv') {
        const headers = ['病历ID', '综合评分', '异常等级', '是否可疑', '间隔评分', '时长评分', '序列评分', '分布评分', '主要因素'];
        const rows = reports.map(r => [
            r.record_id || '',
            r.overall_score?.toFixed(2) || '',
            r.anomaly_level || '',
            r.is_suspicious ? '是' : '否',
            r.interval_score?.score?.toFixed(2) || '',
            r.duration_score?.score?.toFixed(2) || '',
            r.sequence_score?.score?.toFixed(2) || '',
            r.distribution_score?.score?.toFixed(2) || '',
            (r.primary_factors || []).join('; ')
        ]);

        const csv = [headers, ...rows]
            .map(row => row.map(cell => `"${String(cell).replace(/"/g, '""')}"`).join(','))
            .join('\n');

        downloadFile(csv, filename, 'text/csv;charset=utf-8');
        showToast('CSV 导出成功', 'success');
    }

    // ============== 初始化 ==============

    /**
     * 初始化主页面 (index.html)
     */
    function initMainPage() {
        initFileUpload();
        initWeightSliders();
        initAnalyzeButton();
    }

    /**
     * 检查是否有分析结果
     * @returns {Object|null}
     */
    function getAnalysisResult() {
        const stored = sessionStorage.getItem('analysisResult');
        return stored ? JSON.parse(stored) : null;
    }

    /**
     * 清除分析结果
     */
    function clearAnalysisResult() {
        sessionStorage.removeItem('analysisResult');
    }

    // ============== 导出公共 API ==============

    // 将功能暴露到全局
    window.EMRApp = {
        // 工具函数
        showToast,
        downloadFile,
        getLevelLabel,
        getScoreClass,

        // 文件上传
        initFileUpload,
        handleFile,
        getSelectedFile,

        // 权重配置
        initWeightSliders,
        getWeightsConfig,

        // 进度
        resetProgress,
        updateProgress,
        activateProgress,

        // 分析
        performAnalysis,
        initAnalyzeButton,

        // 导出
        exportAsJSON,
        exportAsCSV,

        // 页面初始化
        initMainPage,
        getAnalysisResult,
        clearAnalysisResult
    };

})();