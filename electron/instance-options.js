const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');

function argumentValue(args, name) {
    for(let index = args.length - 1; index >= 0; index--){
        if(args[index].startsWith(`${name}=`)){
            return args[index].slice(name.length + 1);
        }
        if(args[index] === name){
            return args[index + 1];
        }
    }
    return undefined;
}

function instanceOptions(argv, defaultApp = false) {
    const ignored = new Set(['--no-sandbox', '--ozone-platform-hint=auto']);
    const args = argv.slice(defaultApp ? 2 : 1).filter((arg) => !ignored.has(arg));
    const portValue = argumentValue(args, '--port');
    const port = portValue === undefined ? 9337 : Number(portValue);
    if(!Number.isInteger(port) || port < 1 || port > 65535){
        throw new Error('Crosstalk --port must be an integer between 1 and 65535');
    }
    const storageDir = argumentValue(args, '--storage-dir');
    return {
        args,
        port,
        backendOrigin: `http://localhost:${port}`,
        userData: storageDir ? path.join(path.resolve(storageDir), 'desktop') : null,
        label: storageDir ? path.basename(path.resolve(storageDir)) : null,
    };
}

function isolatedInstanceRoot(homeDir) {
    return path.join(homeDir, '.crosstalk-instances');
}

function nextIsolatedStorageDir(homeDir, exists = fs.existsSync) {
    const root = isolatedInstanceRoot(homeDir);
    for(let index = 2; index <= 999; index++){
        const storageDir = path.join(root, `instance-${index}`);
        if(!exists(storageDir)){
            return storageDir;
        }
    }
    throw new Error('No free Crosstalk instance directory');
}

function reticulumConfigForInstance(storageDir) {
    const name = path.basename(storageDir);
    return [
        '[reticulum]',
        'enable_transport = False',
        'share_instance = No',
        `instance_name = ${name}`,
        '',
        '[logging]',
        'loglevel = 4',
        '',
        '[interfaces]',
        '',
        '  [[Default Interface]]',
        '    type = AutoInterface',
        '    enabled = false',
        '',
    ].join('\n');
}

function prepareIsolatedInstance(homeDir, fsImpl = fs) {
    const storageDir = nextIsolatedStorageDir(homeDir, (candidate) => fsImpl.existsSync(candidate));
    const reticulumDir = path.join(storageDir, '.reticulum');
    fsImpl.mkdirSync(reticulumDir, { recursive: true });
    fsImpl.writeFileSync(path.join(reticulumDir, 'config'), reticulumConfigForInstance(storageDir));
    return {
        storageDir,
        reticulumDir,
        label: path.basename(storageDir),
    };
}

function isLocalPortFree(port) {
    return new Promise((resolve) => {
        const server = net.createServer();
        server.unref();
        server.once('error', () => resolve(false));
        server.listen({ port, host: '127.0.0.1', exclusive: true }, () => {
            server.close(() => resolve(true));
        });
    });
}

async function firstFreePort(startPort, isFree = isLocalPortFree) {
    for(let port = startPort; port <= 65535; port++){
        if(await isFree(port)){
            return port;
        }
    }
    throw new Error('No free port for a Crosstalk instance');
}

function isolatedProcessArgs({ appPath, port, storageDir, reticulumDir }) {
    const args = [];
    if(appPath){
        args.push(appPath);
    }
    args.push(
        '--port', String(port),
        '--storage-dir', storageDir,
        '--reticulum-config-dir', reticulumDir,
    );
    return args;
}

module.exports = {
    instanceOptions,
    prepareIsolatedInstance,
    firstFreePort,
    isolatedProcessArgs,
    reticulumConfigForInstance,
};
