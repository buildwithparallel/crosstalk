const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { instanceOptions, prepareIsolatedInstance, firstFreePort, isolatedProcessArgs } = require('../electron/instance-options');

test('normal launch keeps the default port and profile', () => {
    const options = instanceOptions(['/Applications/Crosstalk']);
    assert.equal(options.port, 9337);
    assert.equal(options.userData, null);
});

test('packaged profiles use separate endpoints and desktop storage', () => {
    const first = instanceOptions(['Crosstalk', '--port', '9341', '--storage-dir', '/tmp/duo1']);
    const second = instanceOptions(['Crosstalk', '--port', '9342', '--storage-dir', '/tmp/duo2']);
    assert.equal(first.backendOrigin, 'http://localhost:9341');
    assert.equal(second.backendOrigin, 'http://localhost:9342');
    assert.notEqual(first.userData, second.userData);
    assert.equal(first.userData, path.resolve('/tmp/duo1', 'desktop'));
    assert.equal(first.label, 'duo1');
});

test('source launches remove the Electron application path', () => {
    const options = instanceOptions(['electron', '/project/crosstalk', '--port', '9341'], true);
    assert.deepEqual(options.args, ['--port', '9341']);
    assert.equal(options.port, 9341);
});

test('equals-style options work and the last port wins', () => {
    const options = instanceOptions(['Crosstalk', '--port=9337', '--port=9342', '--storage-dir=/tmp/duo2']);
    assert.equal(options.port, 9342);
    assert.equal(options.label, 'duo2');
});

test('new window gets its own directory, port, and reticulum stack', async () => {
    const home = fs.mkdtempSync(path.join(os.tmpdir(), 'crosstalk-instances-'));
    fs.mkdirSync(path.join(home, '.crosstalk-instances', 'instance-2'), { recursive: true });

    const prepared = prepareIsolatedInstance(home);
    assert.equal(path.basename(prepared.storageDir), 'instance-3');
    assert.equal(prepared.reticulumDir, path.join(prepared.storageDir, '.reticulum'));

    const config = fs.readFileSync(path.join(prepared.reticulumDir, 'config'), 'utf8');
    assert.match(config, /share_instance = No/);
    assert.match(config, /instance_name = instance-3/);
    assert.match(config, /enabled = false/);

    const port = await firstFreePort(9338, async (candidate) => candidate !== 9338 && candidate !== 9339);
    assert.equal(port, 9340);

    assert.deepEqual(isolatedProcessArgs({
        appPath: '/project/crosstalk',
        port,
        storageDir: prepared.storageDir,
        reticulumDir: prepared.reticulumDir,
    }), [
        '/project/crosstalk',
        '--port', '9340',
        '--storage-dir', prepared.storageDir,
        '--reticulum-config-dir', prepared.reticulumDir,
    ]);
});

test('invalid ports are rejected before starting a backend', () => {
    for(const port of ['0', '65536', 'abc', '9341.5']){
        assert.throws(() => instanceOptions(['Crosstalk', '--port', port]), /--port/);
    }
});
