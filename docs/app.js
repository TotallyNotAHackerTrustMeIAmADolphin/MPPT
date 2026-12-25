let port;
let reader;
let writer;
let inputDone;
let outputDone;
let inputStream;
let outputStream;
let syncInterval;
let isConnecting = false;
let isDisconnecting = false;
let autoReconnectInterval;

const connectBtn = document.getElementById('connectBtn');
const stateLine = document.getElementById('state');
const message = document.getElementById('message');
const drawing = document.getElementById('drawing');
const log = document.getElementById('log');
const resetFaultBtn = document.getElementById('resetFaultBtn');
const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');
const startVoltCalBtn = document.getElementById('startVoltCalBtn');
const startCurrCalBtn = document.getElementById('startCurrCalBtn');
const wizardContainer = document.getElementById('wizard-container');

// Limits buttons
const saveLimitsBtn = document.getElementById('saveLimitsBtn');
const resetCounterBtn = document.getElementById('resetCounterBtn');

const settings = [...document.querySelectorAll('[data-set]')];
const ranges = [...document.querySelectorAll('.range')];

const STATES = {
    IDLE: 'Off',
    WAITING: 'Off, starts when the input voltage is right',
    STARTING: 'Testing the FETs',
    CV: 'Running, output at its highest voltage',
    CC: 'Running, output at its highest current',
    CC_IN: 'Running, input at its highest current',
    BROWNOUT: 'Running, input at its lowest voltage',
    MPPT: 'Running, panel at its best voltage',
    SWEEPING: 'Running, looks for the best voltage of the panel',
    REV_I_OUT: 'Power flows back, output at its lowest current',
    REV_I_IN: 'Power flows back, input at its lowest current',
    REV_V: 'Power flows back, input at its highest voltage',
    REV_BROWNOUT: 'Power flows back, output at its lowest voltage',
};
/* The setting that is in control in a state */
const IN_CONTROL = {
    CV: 'limit_Vmax', CC: 'limit_Imax', CC_IN: 'limit_IinMax', BROWNOUT: 'limit_Vmin',
    MPPT: null, SWEEPING: null, // the panel itself
    REV_I_OUT: 'limit_Imin', REV_I_IN: 'limit_IinMin', REV_V: 'limit_VinMax', REV_BROWNOUT: 'limit_VoutMin',
};
/* Why the board refuses, for the reasons that do not speak for themselves. NOT_RUNNING before RUNNING: only the end is compared. */
const REASONS = {
    NOT_RUNNING: 'no current flows while it is off',
    NOT_CALIBRATING: 'start the calibration again',
    RUNNING: 'stop it first',
    BELOW_MINIMUM: 'that is below the lowest current, stop it first',
    INVALID: 'not a valid value',
    CALIBRATING: 'connected for the voltage calibration',
    NOT_STEPPING_DOWN: 'the output voltage must be well below the input voltage',
    INCOMPLETE: 'a point is missing',
    IMPLAUSIBLE: 'the parts cannot be that far off, check the wiring and what you typed',
};
const FLOWS_ABOVE_mA = 100;
let state = null; // null = not connected
let synced = false; // the settings show what the board has

let currentWizMode = 'v'; // 'v' or 'i'

let currentWizStep = 1;

connectBtn.addEventListener('click', async () => {
    if (port) {
        await disconnect();
    } else {
        await connect();
    }
});

// Auto-reconnect when device is plugged back in
if (navigator.serial) {
    navigator.serial.addEventListener('connect', () => {
        if (!port) autoReconnect();
    });
    navigator.serial.addEventListener('disconnect', (e) => {
        if (port && e.target === port) disconnect();
    });
} else {
    connectBtn.disabled = true;
    say('This browser cannot talk to USB devices. Open the page in Chrome or Edge.');
}

async function autoReconnect() {
    if (autoReconnectInterval) return;
    
    stateLine.textContent = 'Not connected, waiting for the board';
    
    autoReconnectInterval = setInterval(async () => {
        if (port || isConnecting) return;
        
        const ports = await navigator.serial.getPorts();
        if (ports.length > 0) {
            console.log('Found paired port, attempting reconnect...');
            // Try the first available port that was previously authorized
            await connect(ports[0]);
        }
    }, 2000);
}

async function connect(existingPort = null) {
    if (isConnecting) return;
    isConnecting = true;
    
    try {
        if (existingPort) {
            port = existingPort;
        } else {
            port = await navigator.serial.requestPort();
        }

        await port.open({ baudRate: 115200 });

        if (autoReconnectInterval) {
            clearInterval(autoReconnectInterval);
            autoReconnectInterval = null;
        }

        stateLine.textContent = 'Connected';
        say('');
        connectBtn.textContent = 'Disconnect';

        const encoder = new TextEncoderStream();
        outputDone = encoder.readable.pipeTo(port.writable);
        outputStream = encoder.writable;
        writer = outputStream.getWriter();

        const decoder = new TextDecoderStream();
        inputDone = port.readable.pipeTo(decoder.writable);
        inputStream = decoder.readable;

        reader = inputStream.getReader();
        startBtn.hidden = stopBtn.hidden = resetCounterBtn.hidden = false;
        
        // Robust fetch: Retry every 2s until success
        if (syncInterval) clearInterval(syncInterval);
        syncInterval = setInterval(() => sendCommand('CMD:GET_LIMITS'), 2000);
        // Also try once immediately after a short grace period
        setTimeout(() => sendCommand('CMD:GET_LIMITS'), 500);
        
        readLoop();
    } catch (err) {
        console.error('Connection failed:', err);
        if (!existingPort) {
            appendToLog('ERROR: ' + err.message);
            port = null;
        }
    } finally {
        isConnecting = false;
    }
}

async function disconnect() {
    if (isDisconnecting) return;
    isDisconnecting = true;

    try {
        if (syncInterval) {
            clearInterval(syncInterval);
            syncInterval = null;
        }
        if (reader) {
            await reader.cancel();
            await inputDone.catch(() => {});
            reader = null;
            inputDone = null;
        }
        if (writer) {
            await writer.close();
            await outputDone.catch(() => {});
            writer = null;
            outputDone = null;
        }
        if (port) {
            await port.close();
            port = null;
        }

        startBtn.hidden = stopBtn.hidden = resetFaultBtn.hidden = resetCounterBtn.hidden = true;
        connectBtn.textContent = 'Connect';
        synced = false;
        state = null;
        showState();
        for (const id of ['Vin_mV', 'Vout_mV']) document.getElementById(id).textContent = '– V';
        for (const id of ['Ain_mA', 'Aout_mA']) document.getElementById(id).textContent = '– A';
        for (const id of ['Win_mW', 'Wout_mW']) document.getElementById(id).textContent = '– W';
        for (const id of ['energyIn', 'energyOut', 'chargeIn', 'chargeOut']) document.getElementById(id).textContent = '';
        ranges.forEach(range => range.querySelector('i').removeAttribute('style'));

        // Start waiting for reconnect
        autoReconnect();
    } catch (err) {
        console.error('Disconnect error:', err);
    } finally {
        isDisconnecting = false;
    }
}

async function readLoop() {
    let buffer = '';
    while (true) {
        try {
            const { value, done } = await reader.read();
            if (done) {
                console.log('Reader done');
                break;
            }
            
            buffer += value;
            let lines = buffer.split('\n');
            buffer = lines.pop(); // Keep the last partial line

            for (let line of lines) {
                line = line.trim();
                if (line) {
                    processLine(line);
                }
            }
        } catch (err) {
            console.error('Read error:', err);
            appendToLog('READ ERROR: ' + err.message);
            break;
        }
    }
}

function processLine(line) {
    if (!line.startsWith('{')) {
        appendToLog(line);
    }
    
    if (line.startsWith('{')) {
        try {
            const data = JSON.parse(line);
            if (data.type === 'telemetry') {
                updateTelemetryUI(data);
            } else if (data.type === 'cal_raw') {
                updateCalibrationUI(data);
            } else if (data.type === 'limits') {
                updateLimitsUI(data);
            }
        } catch (e) {
            console.error('JSON parse error:', e);
            appendToLog(line);
        }
    } else if (line.startsWith('ACK:') || line.startsWith('NACK:')) {
        handleAnswer(line);
    }
}

function updateTelemetryUI(data) {
    for (const id of ['Vin_mV', 'Vout_mV', 'Ain_mA', 'Aout_mA', 'Win_mW', 'Wout_mW']) {
        document.getElementById(id).textContent = (data[id] / 1000).toFixed(id[0] === 'W' ? 1 : 2) + ' ' + id.slice(-1);
    }
    document.getElementById('eff').textContent = data.eff ? data.eff + ' %' : '–';
    document.getElementById('temp_C').textContent = data.temp_C + ' °C';
    showCounted('In', data.Qin_mAh, data.Ein_mWh);
    showCounted('Out', data.Qout_mAh, data.Eout_mWh);
    showConverter(data.duty_x100 / 100, data.Aout_mA);

    for (const range of ranges) {
        const [low, high] = [...range.querySelectorAll('input')].map(input => parseFloat(input.value));
        const at = (data[range.dataset.live] / 1000 - low) / (high - low);
        if (synced && Number.isFinite(at)) range.querySelector('i').style.setProperty('--at', Math.min(Math.max(at, 0), 1));
    }
    state = data.state;
    showState(data.fault_reason);
}

/* What went from the input to the output since the last reset, less what came back. Energy compares the two sides, charge tells
   how full a battery is: it gives back nearly all Ah, but not all Wh. */
function showCounted(port, charge_mAh, energy_mWh) {
    document.getElementById('energy' + port).textContent = (energy_mWh / 1000).toFixed(1) + ' Wh';
    document.getElementById('charge' + port).textContent = (charge_mAh / 1000).toFixed(2) + ' Ah';
}

function showConverter(ratio_percent, currentOut_mA) {
    drawing.dataset.flow = currentOut_mA > FLOWS_ABOVE_mA ? 'forward' : currentOut_mA < -FLOWS_ABOVE_mA ? 'back' : 'none';
    /* Near 100 % both legs switch, see control/modulator.c */
    const legs = ratio_percent === 0 ? '' : ratio_percent < 96 ? 'a' : ratio_percent > 104 ? 'b' : 'a b';
    drawing.dataset.switching = legs;
    const what = { '': 'Off', a: 'Leg A switches', b: 'Leg B switches', 'a b': 'Both legs switch' }[legs];
    document.getElementById('step').textContent = legs ? `${what}, output is ${ratio_percent.toFixed(1)} % of the input` : what;
}

function showState(fault_reason) {
    const fault = state === 'FAULT';
    stateLine.textContent = fault ? 'Fault: ' + (fault_reason || 'unknown').toLowerCase().replaceAll('_', ' ') : STATES[state] || state || 'Not connected';
    stateLine.className = fault ? 'fault' : '';
    resetFaultBtn.hidden = !fault;

    const running = state === 'STARTING' || state in IN_CONTROL;
    for (const input of settings) {
        input.disabled = !synced || (running && input.id !== 'limit_Imax');
        input.parentElement.classList.toggle('active', input.id === IN_CONTROL[state]);
    }
    saveLimitsBtn.disabled = !synced;
    document.getElementById('hint').textContent = !synced ? 'The limits appear when the board is connected.'
        : running ? 'While it runs, only the highest output current can be changed.'
        : 'A lowest current below 0 lets the power flow back in bidirectional mode. Whichever limit is reached first is in control.';
}

function updateLimitsUI(data) {
    clearInterval(syncInterval);
    syncInterval = null;
    synced = true;
    for (const input of settings) {
        if (data[input.dataset.key] !== undefined) showSetting(input, data[input.dataset.key]);
    }
    showState();
}

/* Volts and amperes on the page, mV and mA on the wire. */
function showSetting(input, value) {
    input.value = input.tagName === 'SELECT' ? value : (value / 1000).toFixed(2);
    input.classList.remove('pending');
}

for (const input of settings) {
    input.addEventListener('change', () => {
        const value = input.tagName === 'SELECT' ? parseInt(input.value) : Math.round(parseFloat(input.value) * 1000);
        if (Number.isNaN(value)) {
            sendCommand('CMD:GET_LIMITS');
            return;
        }
        input.classList.add('pending'); // until the board answers with the value it took
        sendCommand(`CMD:${input.dataset.set}:${value}`);
    });
}

function updateCalibrationUI(data) {
    // Route raw ADC values to wizard if open
    if (wizardContainer.style.display === 'flex') {
        const ids = [
            'wiz_Vin_raw_v1', 'wiz_Vout_raw_v1',
            'wiz_Vin_raw_v2', 'wiz_Vout_raw_v2',
            'wiz_Ain_raw_i1', 'wiz_Aout_raw_i1',
            'wiz_Ain_raw_i2', 'wiz_Aout_raw_i2'
        ];
        
        ids.forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                if (id.includes('Vin')) el.textContent = data.Vin_raw;
                if (id.includes('Vout')) el.textContent = data.Vout_raw;
                if (id.includes('Ain')) el.textContent = data.Ain_raw;
                if (id.includes('Aout')) el.textContent = data.Aout_raw;
            }
        });
    }
}

function handleAnswer(line) {
    const taken = line.match(/^ACK:(SET_\w+)_OK:(-?\d+)$/);
    if (taken) {
        const input = settings.find(input => input.dataset.set === taken[1]);
        if (input) showSetting(input, parseInt(taken[2]));
        say('');
    } else if (line === 'ACK:CAL_SAVE_OK') {
        closeWizard();
        say('Calibration stored. The output is off.');
    } else if (line === 'ACK:LIMITS_SAVE_OK') {
        say('Limits stored. The output is off.');
    } else if (line.startsWith('NACK:')) {
        if (line.startsWith('NACK:CAL_')) {
            if (wizardContainer.style.display === 'none') return; // the wizard sends several commands, say it once
            closeWizard();
        }
        const answer = line.slice('NACK:'.length);
        const reason = Object.keys(REASONS).find(key => answer.endsWith(key));
        const what = answer.startsWith('START_') ? 'The board does not start: ' : 'The board refused: ';
        say(what + (reason ? REASONS[reason] : answer.replace('START_', '').toLowerCase().replaceAll('_', ' ')) + '.');
        if (line.startsWith('NACK:SET_')) sendCommand('CMD:GET_LIMITS'); // show what it still has
    }
}

function say(text) {
    message.textContent = text;
    message.hidden = !text;
}

function appendToLog(text) {
    const line = document.createElement('div');
    line.textContent = text;
    log.appendChild(line);
    log.scrollTop = log.scrollHeight;
}

async function sendCommand(cmd) {
    if (!writer) {
        say('Connect the board first.');
        return;
    }
    appendToLog('> ' + cmd);
    await writer.write(cmd + '\n');
}

// Wizard Handlers
function closeWizard() {
    wizardContainer.style.display = 'none';
    sendCommand('CMD:CAL_EXIT'); // also switches the output off
}

startVoltCalBtn.addEventListener('click', () => {
    if (!port) {
        say('Connect the board first.');
        return;
    }
    currentWizMode = 'v';
    currentWizStep = 1;
    sendCommand('CMD:CAL_ENTER');
    sendCommand('CMD:CAL_MODE_V');
    wizShowStep('v', 1);
    wizardContainer.style.display = 'flex';
});

startCurrCalBtn.addEventListener('click', () => {
    if (!port) {
        say('Connect the board first.');
        return;
    }
    currentWizMode = 'i';
    currentWizStep = 1;
    sendCommand('CMD:CAL_ENTER');
    // We don't send MODE_I yet, only after intro step
    wizShowStep('i', 1);
    wizardContainer.style.display = 'flex';
});

window.wizShowStep = (mode, step) => {
    document.querySelectorAll('.wizard-step').forEach(el => el.style.display = 'none');
    const stepEl = document.getElementById(`step-${mode}-${step}`);
    if (stepEl) stepEl.style.display = 'block';
    currentWizMode = mode;
    currentWizStep = step;
};

window.wizEnableCurrentModeFlow = async () => {
    await sendCommand('CMD:CAL_MODE_I');
    await sendCommand('CMD:START');
    wizShowStep('i', 2);
};

window.wizClose = () => {
    if (confirm('Are you sure you want to abort calibration?')) closeWizard();
};

window.wizRecord = async (point) => {
    let inputId, cmdPrefix, multiplier;
    
    if (point.startsWith('V')) {
        inputId = point === 'V_LOW' ? 'wiz_V_low' : 'wiz_V_high';
        cmdPrefix = 'CMD:CAL_' + point;
        multiplier = 1000;
    } else {
        inputId = point === 'I_LOW' ? 'wiz_I_low' : 'wiz_I_high';
        cmdPrefix = 'CMD:CAL_' + point;
        multiplier = 1000;
    }

    const value = document.getElementById(inputId).value;
    const valueInt = Math.round(parseFloat(value) * multiplier);
    await sendCommand(`${cmdPrefix}:${valueInt}`);

    wizShowStep(currentWizMode, currentWizStep + 1);
};

// The board may refuse. Its answer closes the wizard, see handleAnswer.
window.wizFinish = () => sendCommand('CMD:CAL_SAVE');

saveLimitsBtn.addEventListener('click', () => sendCommand('CMD:LIMITS_SAVE'));
resetCounterBtn.addEventListener('click', () => sendCommand('CMD:COUNTER_RESET'));
startBtn.addEventListener('click', () => sendCommand('CMD:START'));
stopBtn.addEventListener('click', () => sendCommand('CMD:STOP'));
resetFaultBtn.addEventListener('click', () => sendCommand('CMD:RESET_FAULT'));
showState();
